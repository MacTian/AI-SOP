# SOP 示例模板与场景说明

`sop_definitions/templates/` 中的模板用于演示 SOP 规则结构，覆盖常见的装配、
检测、包装和设备操作工位。它们默认**失败关闭**：每个步骤都要求唯一的时序动作
标签（`expected_actions`），未加载匹配的动作模型时步骤不会完成；同时每个步骤
也会检查对象与手势证据，静止的 `person` 不会推进流程。

> **非安全联锁**：这些模板不是安全联锁，也不构成任何安全等级或合规认证。
> 上线前必须按实际工位重新标定对象映射、手势、动作标签、ROI、`confirm_frames`
> 和超时，并用真实录像回放验证误报/漏报。

## 模板索引

| 模板 ID | 场景 | 步骤数 | 覆盖工位 | 文件 |
|---|---|---:|---|---|
| `electronics_assembly` | 电子组装 | 5 | 备料、贴装、焊接、目检、功能测试 | `electronics_assembly.yaml` |
| `quality_inspection` | 质量检测 | 5 | 接样、外观检查、尺寸测量、功能验证、记录结果 | `quality_inspection.yaml` |
| `packaging` | 产品包装 | 6 | 备箱、缓冲、放产品、放附件、封箱、贴标 | `packaging.yaml` |
| `machine_operation` | 设备操作 | 8 | 安全检查、上下电、装料、启动/监控加工、取料 | `machine_operation.yaml` |
| `cable_assembly` | 线束装配 | 5 | 取线束、插接端子、锁付螺钉、导通/外观检查、收料 | `cable_assembly.yaml` |

在 SOP 编辑器中点击“模板”即可加载，或调用 `POST /api/sop/templates/{id}/use`
创建自己的 SOP（`GET /api/sop/templates/list` 可列出全部模板）。模板只提供
结构示例，不会替代现场工位验证。

## 场景说明：线束装配（`cable_assembly`）

### 工位与流程

适用于线束/连接器装配工位的顺序合规检查，流程共 5 步：

1. `pick_harness`（取线束）— 从料盒取出待装配线束
2. `insert_connector`（插接端子）— 将线束端头插入连接器并确认到位
3. `fasten_screw`（锁付螺钉）— 用螺丝刀锁紧连接器固定螺钉
4. `check_connection`（导通与外观检查）— 检查插接外观并确认导通结果
5. `pack_harness`（收料）— 将合格线束放入周转箱

### 摄像头视角与识别对象

- 建议固定俯拍或斜俯拍近景，画面同时覆盖料盒、端子/连接器台面、螺钉锁付位
  和检测台或显示器；避免强反光、逆光和人员长时间完全遮挡。
- `expected_objects` 使用 SOP 语义名，由
  `backend/inference/class_mapping.py` 映射到 COCO 类别：`person`、`cable`、
  `connector`、`screwdriver`、`screws`、`monitor`、`box`。
- `expected_gestures` 使用手势分类器支持的标签：`pick_up`、`grab`、`point`、
  `put_down`。未启用 MediaPipe 手势时，步骤仍会等待对象与动作标签。
- 每个步骤的 `expected_actions` 是示例动作标签，**上线前必须替换成实际训练
  的 LSTM/时序动作标签**；未加载动作模型时步骤会保持未完成（失败关闭）。

### 常见误报与规避

| 常见问题 | 原因 | 规避方式 |
|---|---|---|
| 人员站立或路过被误判为操作 | 仅检测到 `person`，或动作标签置信度不足 | 保持默认 `strict_order: true`；保留 `confirm_frames` ≥ 3；必要时提高 `min_confidence` |
| 相邻工位人员/物料串入画面 | 摄像头覆盖范围过大 | 缩小视角或配置 ROI，只保留当前工位关键区域 |
| 线束与其他长条物料混淆 | 通用检测器对相似物体区分度有限 | 固定背景与光照；为工位训练专用检测模型或调整类别映射并复测 |
| 端子、螺钉等小目标漏检 | 小目标在 640 输入下像素不足 | 使用近景俯拍或更高分辨率采集；关键步骤以动作标签为主、对象为辅 |
| 动作过快漏判或过慢超时 | `confirm_frames`、推理间隔与 `timeout` 不匹配 | 用现场录像调整 `timeout`、`confirm_frames` 与 `SOP_INFERENCE_INTERVAL` 后回放验证 |
| 误把“已插接”判为完成 | 动作与对象证据不同步 | 结合 `expected_actions` 与对象证据；对关键步骤增加连续帧确认或二次复核步骤 |

### 上线前标定步骤

1. 在 SOP 编辑器中加载 `cable_assembly` 模板并另存为现场 SOP。
2. 按实际工位替换 `expected_actions` 为已训练的动作标签，按需调整
   `expected_objects`、`expected_gestures`、`min_confidence`、`required_count`。
3. 用真实录像通过视频分析/回放验证步骤顺序、误报与超时，调整
   `confirm_frames`、`timeout` 与 `estimated_duration`。
4. 检查 `/health` 的 `inference_health` 为 `ready` 且未降级为 mock，确认时序
   动作模型已加载后再投入试运行。
5. 在受控条件下试运行并保留操作记录与截图，人工抽查后再扩大范围。

## 贡献新模板

欢迎提交新的工位模板（参考
[Issue #4](https://github.com/MacTian/AI-SOP/issues/4)）：

- 放在 `sop_definitions/templates/`，文件名与 `sop_id` 一致。
- `name` 包含“示例模板”，`description` 说明“需按工位标定”，并注明不是安全联锁。
- 每个步骤只使用一个唯一的 `expected_actions` 标签，对象与手势落在现有映射内。
- 在 `tests/test_template_judgment.py` 的 `TEMPLATE_IDS` 中登记，并在此文档补充场景说明
  （工位流程、摄像头视角、识别对象、常见误报与规避方式）。
- 不要把密码、内网地址或敏感画面写入模板与说明。
