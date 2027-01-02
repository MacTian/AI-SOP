# 使用真实录制数据训练 LSTM 时序模型

此前 `/api/training/lstm/train` 只使用合成数据，无法反映现场动作分布。现在提供两条
真实数据路径：

## 1. 从 Training 录制会话直接训练

1. 在 Training 页面开始录制并完成一次完整 SOP 操作（每帧会保存融合特征：
   YOLO 80 类 count/confidence + MediaPipe 手部 126 维 = 286 维）。
2. 停止录制并运行分析（得到步骤时间段）。
3. 导出数据集或直接训练：

```bash
# 导出 .npz（可选步骤，用于留档/离线分析）
curl -fsS -H "Authorization: Bearer $TOKEN" \
  "http://127.0.0.1:8000/api/training/lstm/session-dataset?timesteps=16&stride=8" \
  -o lstm_dataset.npz

# 直接用录制会话训练（80/20 分层切分验证集）
curl -fsS -X POST -H "Authorization: Bearer $TOKEN" \
  -F "timesteps=16" -F "epochs=30" -F "hidden_size=128" -F "validation_split=0.2" \
  "http://127.0.0.1:8000/api/training/lstm/train-session"
```

每个分析步骤按 `_start_time`/`_end_time` 切分为类别，短片段通过首尾重复补齐到
`timesteps`，滑动窗口默认步长为 `timesteps // 2`。

## 2. 上传外部标注的 NPZ 数据集

```bash
python scripts/make_lstm_dataset.py --output /tmp/lstm_demo.npz --classes 3
curl -fsS -X POST -H "Authorization: Bearer $TOKEN" \
  -F "file=@/tmp/lstm_demo.npz" \
  -F "num_classes=3" -F "epochs=30" -F "hidden_size=128" \
  -F "validation_split=0.2" \
  -F "class_names=取件,装配,放置" \
  "http://127.0.0.1:8000/api/training/lstm/train-dataset"
```

NPZ 要求（`allow_pickle=False`，不接受对象数组载荷）：

| 键 | 形状/类型 | 说明 |
|----|-----------|------|
| `X` | `(samples, timesteps, 286)` float32 | 融合特征序列，必须有限值 |
| `y` | `(samples,)` int | 类别索引，范围 `[0, num_classes)` |
| `lengths`（可选） | `(samples,)` | 当前训练按固定窗口处理，忽略该字段 |

默认上限由 `SOP_LSTM_DATASET_MAX_BYTES` 控制（64 MiB），类别数 2–100，
至少需要两个类别和两条样本。

## 返回的评估指标

训练结果包含：

- `final_accuracy` / `final_loss`：训练集末轮指标
- `validation_accuracy` / `validation_loss`：分层留出集指标（无验证集时为 `null`）
- `training_samples` / `validation_samples`
- `confusion_matrix`：`num_classes × num_classes`，行=真实类别，列=预测类别
- `class_names`、`model_path`、`history`

模型仍保存到 `SOP_LSTM_MODEL_PATH` 指向的默认路径
（`backend/inference/models/lstm_step_classifier.pt`），元数据中记录
`source=recorded` 与验证集准确率。上线前请在独立留出视频上复核步级
precision/recall 与误报率，不要把训练集准确率当作验收依据。
