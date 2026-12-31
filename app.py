"""Streamlit entry point for the community safety face recognition course demo."""

from __future__ import annotations

import csv
import io
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import streamlit as st  # type: ignore
except Exception:  # pragma: no cover - the minimal test environment may lack Streamlit
    st = None

import auth
import database
import recognition


ROOT = Path(__file__).resolve().parent
SAVED_IMAGES_DIR = ROOT / "data" / "saved_images"
CONSENT_TEXT = (
    "我已知晓本系统只在公共通道和楼栋入口用于课程演示。我同意在本机登记人脸特征，"
    "默认保留 7 天，并知晓可以撤回授权、要求删除数据。识别结果只用于提示工作人员人工核验，"
    "不会自动处罚、自动报警或生成黑名单。"
)
STATUS_LABELS = {
    "authorized": "已授权居民",
    "unknown": "访客/未知",
    "unconfirmed": "无法确认",
}


def _now_label() -> str:
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S")


def _user() -> auth.User:
    return st.session_state.user


def _audit(action: str, target_type: str | None = None, target_id: str | int | None = None, detail: str = "") -> None:
    user = _user()
    database.insert_audit(
        actor_username=user.username,
        actor_role=user.role,
        action=action,
        target_type=target_type,
        target_id=target_id,
        detail=detail,
    )


def _model_banner(status: recognition.ModelStatus) -> None:
    if status.mode == "real":
        st.success("真实本地模式 · OpenCV YuNet + SFace 已加载。不会调用云端人脸识别 API。")
    else:
        st.warning(f"当前为模拟模式 · {status.message} 模拟结果不代表真实识别性能。")


def _threshold(status: recognition.ModelStatus) -> float:
    configured = float(database.get_setting("match_threshold", str(recognition.REAL_COSINE_THRESHOLD)) or recognition.REAL_COSINE_THRESHOLD)
    return configured if status.mode == "real" else recognition.MOCK_COSINE_THRESHOLD


def login_screen() -> None:
    st.title("社区善意安防系统")
    st.caption("课程作业原型 · 本地优先 · 人工复核")
    st.info("系统只模拟公共通道和楼栋入口，不监控室内或私人空间。请使用课程演示账号登录。")
    with st.form("login_form"):
        username = st.text_input("账号", placeholder="admin / security / auditor")
        password = st.text_input("密码", type="password")
        submitted = st.form_submit_button("登录", type="primary")
    if submitted:
        user = auth.authenticate(username, password)
        if user:
            st.session_state.user = user
            st.session_state.page = "首页"
            database.insert_audit(actor_username=user.username, actor_role=user.role, action="login", detail="本地课程演示登录")
            st.rerun()
        else:
            st.error("账号或密码不正确。")
    with st.expander("查看课程演示账号"):
        for username, password, description in auth.demo_credentials():
            st.code(f"{username} / {password}")
            st.caption(description)


def home_page(status: recognition.ModelStatus) -> None:
    st.title("社区安防人脸识别系统")
    st.caption("善意创新方案 · 公共区域安全辅助")
    _model_banner(status)
    st.warning("本系统只用于课程演示，不作为自动处罚依据。任何识别结果都需要人工复核。")
    counts = database.dashboard_counts()
    cols = st.columns(3)
    cols[0].metric("已登记居民数", counts["residents"])
    cols[1].metric("今日识别次数", counts["recognitions_today"])
    cols[2].metric("待人工复核告警数", counts["pending_reviews"])
    st.subheader("社区场景与摄像头边界")
    left, right = st.columns([1.1, 0.9])
    with left:
        st.markdown(
            """
            **覆盖范围**

            - 公共通道
            - 楼栋入口和门厅

            **明确禁止**

            - 住户室内
            - 住户门口和私人空间
            - 任何未经协商的隐蔽监控
            """
        )
    with right:
        st.info("原始识别图片默认不保存。系统默认只保存经同意的人脸特征、必要事件字段和审计日志，保留期为 7 天。")
        st.success("未知人员不会被强行匹配为某位居民。低于阈值或图像质量不足时，结果会显示为“访客/未知”或“无法确认”。")
    st.subheader("当前角色")
    st.write(f"{_user().display_name} · {_user().role_label}")


def resident_registration_page(status: recognition.ModelStatus) -> None:
    st.title("居民登记")
    st.caption("只在获得明确同意后登记。原始照片默认不写入数据库。")
    if not auth.can(_user(), "register"):
        st.warning("当前角色不能登记居民。请由管理员完成登记。")
        _show_residents_table()
        return
    with st.form("resident_register_form", clear_on_submit=True):
        name = st.text_input("姓名或演示称呼", placeholder="例如：演示居民A")
        building_unit = st.text_input("楼栋房号", placeholder="例如：A-101")
        contact = st.text_input("联系方式", placeholder="课程演示可填写 demo@example.invalid")
        photos = st.file_uploader("上传一张或多张经本人同意的人脸照片", type=["jpg", "jpeg", "png"], accept_multiple_files=True)
        st.markdown("**知情同意**")
        st.info(CONSENT_TEXT)
        consent = st.checkbox("我已向本人说明用途、保留期限、撤回和删除方式，并获得明确同意。")
        submitted = st.form_submit_button("保存居民登记", type="primary")
    if submitted:
        if not all([name.strip(), building_unit.strip(), contact.strip()]):
            st.error("姓名、楼栋房号和联系方式都必须填写。")
            return
        if not consent:
            st.error("未勾选知情同意，系统不会保存人脸特征。")
            return
        if not photos:
            st.error("请上传至少一张照片，或在模拟模式中使用下方的演示居民脚本。")
            return
        features: list[list[float]] = []
        for uploaded in photos:
            result = recognition.process_image_bytes(uploaded.getvalue(), status)
            if not result["faces"]:
                st.error(f"{uploaded.name} 未检测到可用人脸，请更换图片。")
                return
            features.append(result["faces"][0]["feature"])
        template = recognition.average_features(features)
        resident_id = database.add_resident(name=name, building_unit=building_unit, contact=contact, template=template, template_count=len(features), source="user")
        _audit("register_resident", "resident", resident_id, f"已确认同意，样本数={len(features)}，模式={status.mode}")
        st.success(f"居民登记成功。居民编号 {resident_id}，已保存特征，未保存原始照片。")
    st.divider()
    st.subheader("演示数据")
    st.caption("使用 seed_demo_data.py 生成明确标记的模拟居民，不包含真实姓名、联系方式或照片。")
    if st.button("生成 mock 演示居民", disabled=not auth.can(_user(), "register")):
        _seed_inside_app()
        st.success("已生成 3 条 mock 演示居民，可到“人脸识别”页生成对应的模拟样本。")
    _show_residents_table()


def _seed_inside_app() -> None:
    demo = [
        ("演示居民A", "A-101", "demo-a@example.invalid", "resident-a"),
        ("演示居民B", "B-202", "demo-b@example.invalid", "resident-b"),
        ("演示居民C", "C-303", "demo-c@example.invalid", "resident-c"),
    ]
    existing = {row["name"] for row in database.get_residents()}
    for name, unit, contact, seed in demo:
        if name in existing:
            continue
        resident_id = database.add_resident(name=name, building_unit=unit, contact=contact, template=recognition.mock_feature_from_seed(seed), template_count=1, source="mock_demo")
        _audit("seed_demo_resident", "resident", resident_id, "明确标记的 mock 数据")


def _show_residents_table() -> None:
    residents = database.get_residents()
    if not residents:
        st.info("当前没有已登记居民。")
        return
    display = [
        {
            "编号": row["id"],
            "姓名": row["name"],
            "楼栋房号": row["building_unit"],
            "联系方式": row["contact"],
            "授权状态": row["consent_status"],
            "样本数": row["template_count"],
            "来源": row["source"],
            "同意时间": row["consent_at"],
        }
        for row in residents
    ]
    st.dataframe(display, use_container_width=True, hide_index=True)


def _input_from_demo(status: recognition.ModelStatus) -> tuple[bytes | None, str, str]:
    with st.expander("生成明确标记的 mock 识别样本"):
        seed_name = st.selectbox("演示样本", ["演示居民A", "演示居民B", "陌生访客"], key="mock_seed_name")
        if st.button("生成 mock 样本", key="generate_mock_sample"):
            seed = {"演示居民A": "resident-a", "演示居民B": "resident-b", "陌生访客": "visitor-x"}[seed_name]
            st.session_state.mock_payload = recognition.create_mock_demo_payload(seed)
            st.session_state.mock_payload_label = seed_name
        if st.session_state.get("mock_payload"):
            st.caption(f"当前样本：{st.session_state.get('mock_payload_label', 'mock')}。系统会明确使用模拟特征，不代表真实识别。")
            return st.session_state.mock_payload, "mock_demo", str(st.session_state.get("mock_payload_label", "mock"))
    return None, "", ""


def face_recognition_page(status: recognition.ModelStatus) -> None:
    st.title("人脸识别")
    st.caption("结果只有三类：已授权居民、访客/未知、无法确认。低于阈值时不会强行显示居民姓名。")
    if not auth.can(_user(), "recognize"):
        st.warning("当前角色不能执行识别。安保人员和管理员可以使用识别台。")
        return
    _model_banner(status)
    threshold = _threshold(status)
    st.write(f"当前有效阈值：`{threshold:.3f}` · 处理位置：本机 · 处理时间会显示在结果卡片中")
    uploaded = st.file_uploader("上传图片", type=["jpg", "jpeg", "png"], key="recognition_upload")
    camera = st.camera_input("浏览器摄像头拍照", key="recognition_camera")
    demo_payload, demo_type, demo_label = _input_from_demo(status)
    image_bytes: bytes | None = None
    input_type = ""
    source_label = ""
    if uploaded is not None:
        image_bytes, input_type, source_label = uploaded.getvalue(), "upload", uploaded.name
    elif camera is not None:
        image_bytes, input_type, source_label = camera.getvalue(), "camera", "browser_camera"
    elif demo_payload is not None:
        image_bytes, input_type, source_label = demo_payload, demo_type, demo_label
    if image_bytes is None:
        st.info("请上传图片、使用摄像头拍照，或生成一个明确标注的 mock 样本。")
        return
    if input_type != "mock_demo":
        try:
            st.image(image_bytes, caption=source_label, use_container_width=True)
        except Exception:
            st.caption(f"已收到输入：{source_label}")
    else:
        st.info(f"当前输入是 mock 样本“{source_label}”，没有真实照片，识别结果会标记为模拟模式。")
    save_original = st.checkbox("我明确点击保存本次原始图片（仅用于课程演示）", value=False)
    if not st.button("开始识别", type="primary"):
        return
    # Mock payloads are intentionally routed through the deterministic mock
    # feature path even when the real YuNet/SFace models are available. This
    # keeps the demo sample usable without pretending it is a real photograph.
    batch = (
        recognition.process_mock_demo_payload(image_bytes)
        if input_type == "mock_demo"
        else recognition.process_image_bytes(image_bytes, status)
    )
    residents = database.get_residents(active_only=True)
    if not batch["faces"]:
        results = [{"status": "unconfirmed", "resident": None, "similarity": None, "mode": batch["mode"], "reason": batch.get("message", "未检测到人脸"), "quality": 0.0}]
    else:
        results = []
        for face in batch["faces"]:
            result = recognition.classify_face(face, residents, batch["mode"], threshold)
            result["quality"] = face.get("quality")
            result["bbox"] = face.get("bbox")
            results.append(result)
    st.session_state.last_recognition = {"batch": batch, "results": results, "input_type": input_type, "source_label": source_label, "threshold": threshold, "image_bytes": image_bytes, "save_original": save_original}
    _persist_recognition_events(st.session_state.last_recognition)
    st.rerun()
    

def _persist_recognition_events(result_state: dict[str, Any]) -> None:
    batch = result_state["batch"]
    results = result_state["results"]
    for index, result in enumerate(results):
        resident = result.get("resident")
        event_id = database.insert_event(
            resident_id=resident.get("id") if resident else None,
            status=result["status"],
            similarity=result.get("similarity"),
            threshold=float(result_state["threshold"]),
            processing_ms=float(batch.get("processing_ms", 0)),
            mode=batch.get("mode", "mock"),
            input_type=result_state.get("input_type", "upload"),
            face_count=len(results),
            quality=result.get("quality"),
        )
        if result_state.get("save_original"):
            SAVED_IMAGES_DIR.mkdir(parents=True, exist_ok=True)
            path = SAVED_IMAGES_DIR / f"event_{event_id}.bin"
            path.write_bytes(result_state["image_bytes"])
            database.set_event_saved_image(event_id, str(path.relative_to(ROOT)))
        _audit("recognition_event", "recognition_event", event_id, f"状态={STATUS_LABELS[result['status']]}；模式={batch.get('mode')}；第{index + 1}张脸")


def show_last_recognition() -> None:
    state = st.session_state.get("last_recognition")
    if not state:
        return
    st.divider()
    st.subheader("最近一次识别结果")
    batch = state["batch"]
    st.caption(f"处理时间：{batch.get('processing_ms', 0):.2f} ms · 模式：{batch.get('mode', 'mock')} · 人脸数量：{len(state['results'])}")
    for index, result in enumerate(state["results"], start=1):
        label = STATUS_LABELS[result["status"]]
        if result["status"] == "authorized":
            st.success(f"人脸 {index} · {label} · {result['resident']['name']} · 相似度 {result['similarity']:.3f} · 阈值 {state['threshold']:.3f}")
        elif result["status"] == "unknown":
            score = "无" if result.get("similarity") is None else f"{result['similarity']:.3f}"
            st.warning(f"人脸 {index} · {label} · 相似度 {score} · 阈值 {state['threshold']:.3f} · 不显示强行匹配姓名")
        else:
            st.error(f"人脸 {index} · {label} · {result.get('reason', '需要人工复核')}")
        st.write(f"质量分：{result.get('quality', 0):.3f} · 状态：{result.get('reason', '待人工复核')} · 事件已写入审计日志")
    if batch.get("mode") == "mock":
        st.warning("当前为模拟模式，以上结果只验证页面流程，不能证明真实识别准确率。")


def review_page() -> None:
    st.title("告警和人工复核")
    st.caption("未知和无法确认事件进入待复核队列。系统不会自动处罚、自动报警或生成黑名单。")
    if not auth.can(_user(), "review"):
        st.warning("当前角色没有人工复核权限。")
        return
    events = database.get_events(pending_only=True)
    if not events:
        st.success("当前没有待复核事件。")
        return
    for event in events:
        with st.container(border=True):
            st.markdown(f"**事件 #{event['id']}** · {STATUS_LABELS.get(event['status'], event['status'])} · {event['created_at']}")
            st.write(f"模式：{event['mode']} · 相似度：{event['similarity'] if event['similarity'] is not None else '无'} · 质量：{event['quality'] if event['quality'] is not None else '无'} · 输入：{event['input_type']}")
            note = st.text_input("复核备注", key=f"review_note_{event['id']}")
            choice = st.selectbox("复核动作", ["confirmed", "rejected", "false_positive"], format_func=lambda item: {"confirmed": "确认事件", "rejected": "驳回事件", "false_positive": "标记误报"}[item], key=f"review_choice_{event['id']}")
            if st.button("提交复核", key=f"submit_review_{event['id']}"):
                database.review_event(event["id"], choice, _user().username, note)
                _audit("review_event", "recognition_event", event["id"], f"复核动作={choice}；备注={note}")
                st.success("复核结果已保存到审计日志。")
                st.rerun()


def data_management_page() -> None:
    st.title("数据管理")
    st.caption("查看必要字段，撤回授权、删除居民数据、清理过期特征并导出审计日志。")
    if _user().role != "admin":
        st.warning("数据管理只对管理员开放。审计人员请使用“审计日志”页。")
        return
    residents = database.get_residents()
    st.subheader("居民登记信息")
    _show_residents_table()
    if auth.can(_user(), "withdraw"):
        st.markdown("**撤回授权或删除居民**")
        options = {f"#{row['id']} · {row['name']} · {row['building_unit']}": row["id"] for row in residents}
        if options:
            selected_label = st.selectbox("选择居民", list(options), key="resident_mutation_select")
            col1, col2 = st.columns(2)
            if col1.button("撤回授权并清除特征", key="revoke_resident"):
                resident_id = options[selected_label]
                database.revoke_resident(resident_id)
                _audit("withdraw_consent", "resident", resident_id, "撤回授权并清除人脸特征")
                st.success("授权已撤回，人脸特征已清除。")
                st.rerun()
            if col2.button("删除居民全部数据", key="delete_resident"):
                resident_id = options[selected_label]
                database.delete_resident(resident_id)
                _audit("delete_resident", "resident", resident_id, "删除居民登记和关联数据")
                st.success("居民数据已删除。")
                st.rerun()
    else:
        st.info("当前角色只能查看居民登记信息。")
    st.divider()
    st.subheader("识别事件")
    events = database.get_events(limit=300)
    st.dataframe(events, use_container_width=True, hide_index=True)
    st.divider()
    st.subheader("审计日志导出")
    audit_csv = database.export_audit_csv()
    st.download_button("下载审计日志 CSV", data=audit_csv.encode("utf-8-sig"), file_name="audit_logs.csv", mime="text/csv")
    if auth.can(_user(), "cleanup"):
        if st.button("手动清理 7 天前特征和识别事件"):
            result = database.cleanup_expired_data(7)
            _audit("cleanup_expired_data", detail=f"清理特征={result['features']}，事件={result['events']}")
            st.success(f"清理完成。特征 {result['features']} 条，事件 {result['events']} 条。")


def settings_page(status: recognition.ModelStatus) -> None:
    st.title("权限与设置")
    st.caption("管理员可以修改真实模型阈值。模拟模式使用固定的 0.900 阈值，避免把模拟结果冒充真实识别。")
    if _user().role != "admin":
        st.warning("系统设置只对管理员开放。")
        return
    _model_banner(status)
    st.subheader("当前账号")
    st.write(f"{_user().display_name} · {_user().role_label} · `{_user().username}`")
    st.subheader("角色权限")
    st.table([
        {"角色": "管理员", "权限": "登记、删除、撤回、修改阈值、识别、复核、审计、公平性"},
        {"角色": "安保人员", "权限": "识别、告警复核、查看必要日志"},
        {"角色": "审计人员", "权限": "只查看审计日志"},
    ])
    st.subheader("数据策略")
    st.info("特征和识别事件默认保留 7 天。原始识别图片默认不保存，只有演示者在识别页面明确勾选后才会保存到本机 data/saved_images。")
    if auth.can(_user(), "threshold"):
        current = float(database.get_setting("match_threshold", str(recognition.REAL_COSINE_THRESHOLD)) or recognition.REAL_COSINE_THRESHOLD)
        new_value = st.number_input("真实 SFace 余弦相似度阈值", min_value=0.1, max_value=0.99, value=current, step=0.01, format="%.3f")
        if st.button("保存阈值"):
            database.set_setting("match_threshold", new_value)
            _audit("update_threshold", "setting", "match_threshold", f"阈值={new_value:.3f}")
            st.success("阈值已保存。模拟模式仍使用固定模拟阈值。")
    else:
        st.write(f"当前真实模型阈值：{float(database.get_setting('match_threshold', str(recognition.REAL_COSINE_THRESHOLD)) or recognition.REAL_COSINE_THRESHOLD):.3f}")


def fairness_page() -> None:
    st.title("公平性测试")
    st.caption("系统不会从人脸图像自动推断年龄、性别、种族或其他敏感属性。这里只使用测试数据中已授权提供的分组标签，并用同一个识别阈值比较各组表现。")
    if not auth.can(_user(), "fairness"):
        st.warning("当前角色没有公平性测试权限。")
        return
    with st.form("fairness_case_form"):
        group_type = st.selectbox("分组类型", ["年龄", "性别", "种族/族裔", "其他已授权标签"])
        group = st.text_input("已授权分组值", placeholder="例如：18-35，值应来自已授权测试数据")
        expected = st.selectbox("真实标签", ["authorized", "unknown"])
        predicted = st.selectbox("系统预测标签", ["authorized", "unknown", "unconfirmed"])
        score_text = st.text_input("相似度分数，可选", placeholder="例如 0.412")
        add = st.form_submit_button("添加测试样本")
    if add:
        try:
            score = float(score_text) if score_text.strip() else None
        except ValueError:
            st.error("相似度必须是数字。")
            score = None
        if not group.strip():
            st.error("请填写已授权分组标签。")
        else:
            group_key = f"{group_type}:{group.strip()}"
            database.add_fairness_case(group_key, expected, predicted, score)
            _audit("add_fairness_case", "fairness_case", detail=f"分组={group_key}")
            st.success("测试样本已保存。")
    template = "group_type,group,expected,predicted,score\n年龄,18-35,authorized,authorized,0.91\n性别,组A,unknown,unknown,0.22\n种族/族裔,组B,authorized,authorized,0.88\n"
    st.download_button("下载公平性测试 CSV 模板", data=template.encode("utf-8-sig"), file_name="fairness_template.csv", mime="text/csv")
    csv_upload = st.file_uploader("导入授权测试 CSV", type=["csv"], help="列名至少包括 group、expected、predicted，可选 group_type、score。分组标签必须来自已授权测试数据。")
    if csv_upload is not None and st.button("导入 CSV 测试样本"):
        text = csv_upload.getvalue().decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        added = 0
        for row in reader:
            if not row.get("group") or not row.get("expected") or not row.get("predicted"):
                continue
            score = float(row["score"]) if row.get("score") else None
            group_type = (row.get("group_type") or "已授权标签").strip()
            group_key = f"{group_type}:{row['group'].strip()}"
            database.add_fairness_case(group_key, row["expected"], row["predicted"], score, source="csv")
            added += 1
        _audit("import_fairness_csv", "fairness_case", detail=f"导入样本={added}")
        st.success(f"已导入 {added} 条样本。")
    cases = database.get_fairness_cases()
    if not cases:
        st.info("还没有授权测试样本。")
        return
    metrics = _fairness_metrics(cases)
    st.subheader("分组指标")
    display_metrics = [{key: value for key, value in row.items() if not key.startswith("_")} for row in metrics]
    st.dataframe(display_metrics, use_container_width=True, hide_index=True)
    if any(row["样本数"] < 30 for row in metrics):
        st.warning("至少一个测试组样本少于 30。当前结论不可靠，只能作为探索性结果。")
    if len(metrics) >= 2:
        accuracy_gap = max(row["_准确率"] for row in metrics) - min(row["_准确率"] for row in metrics)
        far_gap = max(row["FAR"] for row in metrics) - min(row["FAR"] for row in metrics)
        frr_gap = max(row["FRR"] for row in metrics) - min(row["FRR"] for row in metrics)
        st.write(f"组间准确率差异：{accuracy_gap:.1%} · FAR 差异：{far_gap:.1%} · FRR 差异：{frr_gap:.1%}")
        enough_samples = all(row["样本数"] >= 30 for row in metrics)
        if enough_samples and max(accuracy_gap, far_gap, frr_gap) <= 0.05:
            st.success("满足课程演示门槛：各组样本数不少于 30，且准确率/FAR/FRR 组间差异不超过 5 个百分点。该结果仍需要独立测试和人工复核。")
        else:
            st.warning("未达到课程演示门槛，不能宣称不同分组具有同等识别精度。应补充代表性测试数据或调整模型后重新评估。")
    max_far = max(row["FAR"] for row in metrics) if metrics else 0
    max_frr = max(row["FRR"] for row in metrics) if metrics else 0
    st.metric("最大 FAR", f"{max_far:.1%}")
    st.metric("最大 FRR", f"{max_frr:.1%}")
    if st.button("清空公平性测试数据", disabled=_user().role != "admin"):
        database.clear_fairness_cases()
        _audit("clear_fairness_cases", "fairness_case", detail="清空测试数据")
        st.rerun()


def _fairness_metrics(cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups = sorted({str(row["group_label"]) for row in cases})
    result = []
    for group in groups:
        rows = [row for row in cases if str(row["group_label"]) == group]
        unknown = [row for row in rows if row["expected_label"] == "unknown"]
        authorized = [row for row in rows if row["expected_label"] == "authorized"]
        false_accepts = sum(row["predicted_label"] == "authorized" for row in unknown)
        false_rejects = sum(row["predicted_label"] != "authorized" for row in authorized)
        correct = sum((row["expected_label"] == "authorized") == (row["predicted_label"] == "authorized") for row in rows)
        result.append({
            "分组": group,
            "样本数": len(rows),
            "准确率": f"{correct / len(rows):.1%}" if rows else "—",
            "_准确率": correct / len(rows) if rows else 0.0,
            "FAR": false_accepts / len(unknown) if unknown else 0.0,
            "FRR": false_rejects / len(authorized) if authorized else 0.0,
        })
    return result


def anonymous_page() -> None:
    st.title("匿名替代方案")
    st.caption("匿名人流统计只展示模拟聚合数据，不建立人脸模板，也不识别个人身份。")
    data = [
        {"时段": "周一 08:00", "匿名人数": 46, "异常事件": 0},
        {"时段": "周一 12:00", "匿名人数": 78, "异常事件": 1},
        {"时段": "周一 18:00", "匿名人数": 92, "异常事件": 0},
        {"时段": "周二 08:00", "匿名人数": 51, "异常事件": 0},
        {"时段": "周二 18:00", "匿名人数": 88, "异常事件": 2},
        {"时段": "周三 22:00", "匿名人数": 17, "异常事件": 0},
    ]
    st.dataframe(data, use_container_width=True, hide_index=True)
    st.subheader("方案比较")
    st.table([
        {"方案": "人脸识别辅助", "治安效果": "可提示已登记居民", "隐私成本": "高", "部署成本": "中高", "误报风险": "需要阈值和人工复核"},
        {"方案": "匿名人流统计", "治安效果": "发现拥挤和异常时段", "隐私成本": "低", "部署成本": "低到中", "误报风险": "不产生身份误报"},
        {"方案": "照明和求助按钮", "治安效果": "提升可见性和求助速度", "隐私成本": "低", "部署成本": "中", "误报风险": "依赖人工触发"},
    ])
    st.success("优先使用匿名方案的场景包括排班、拥挤度管理、照明优化和公共区域热力统计。只有在必要、经过协商且有人工复核的入口核验场景中，才考虑人脸模板。")


def audit_page() -> None:
    st.title("审计日志")
    if not auth.can(_user(), "audit"):
        st.warning("当前角色没有审计日志权限。")
        return
    rows = database.get_audit_logs()
    st.dataframe(rows, use_container_width=True, hide_index=True)
    st.download_button("下载审计日志 CSV", data=database.export_audit_csv().encode("utf-8-sig"), file_name="audit_logs.csv", mime="text/csv")


def main() -> None:
    if st is None:
        print("缺少 Streamlit。请使用 Python 3.11 创建虚拟环境并执行 pip install -r requirements.txt。")
        return
    st.set_page_config(page_title="社区善意安防", page_icon="🛡️", layout="wide")
    database.init_db()
    # Enforce the seven-day default at every app start. The data-management
    # page also exposes the same cleanup as an explicit manual action.
    database.cleanup_expired_data(7)
    if "user" not in st.session_state:
        login_screen()
        return
    status = recognition.get_model_status()
    with st.sidebar:
        st.title("社区善意安防")
        st.caption(f"{_user().display_name} · {_user().role_label}")
        page = st.radio("导航", ["首页", "居民登记", "人脸识别", "告警/人工复核", "数据管理", "权限与设置", "公平性测试", "匿名替代方案", "审计日志"], key="page")
        st.divider()
        st.caption("摄像头范围：公共通道和楼栋入口")
        st.caption("数据保留：默认 7 天")
        if st.button("退出登录"):
            _audit("logout", detail="本地课程演示退出")
            del st.session_state.user
            st.rerun()
    if page == "首页":
        home_page(status)
    elif page == "居民登记":
        resident_registration_page(status)
    elif page == "人脸识别":
        face_recognition_page(status)
        show_last_recognition()
    elif page == "告警/人工复核":
        review_page()
    elif page == "数据管理":
        data_management_page()
    elif page == "权限与设置":
        settings_page(status)
    elif page == "公平性测试":
        fairness_page()
    elif page == "匿名替代方案":
        anonymous_page()
    elif page == "审计日志":
        audit_page()


if __name__ == "__main__":
    main()

