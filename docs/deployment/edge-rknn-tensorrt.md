# Edge Inference: RKNN and TensorRT

> Status: backend skeleton + contract. Hardware validation is still required
> before production acceptance.

## Backend matrix

| Backend | `SOP_INFERENCE_BACKEND` | Model | Runtime | Verified here |
|---------|-------------------------|-------|---------|---------------|
| PyTorch | `torch` | `.pt` | ultralytics | yes |
| ONNX Runtime | `onnx` | `.onnx` | onnxruntime | yes |
| RKNN | `rknn` | `.rknn` | rknnlite | skeleton + fake-session tests |
| TensorRT | `tensorrt` | `.engine` | tensorrt | skeleton + failure tests |

All backends implement `DetectorBackend`. RKNN and TensorRT reuse the ONNX
adapter's letterbox preprocessing, output decoding (raw or end-to-end NMS),
and per-class NMS.

## Configuration

```bash
export SOP_INFERENCE_BACKEND=rknn
export SOP_RKNN_MODEL_PATH=models/yolo26n.rknn
export SOP_INFERENCE_STRICT=true     # fail instead of mock fallback
```

TensorRT uses `SOP_TENSORRT_ENGINE_PATH`. Class names are read from
`<model>.names.json`; export the sidecar alongside the edge model.

## RK3588 export outline

On an x86 build host with `rknn-toolkit2`:

```python
from rknn.api import RKNN

rknn = RKNN()
rknn.config(target_platform="rk3588")
rknn.load_onnx(model="models/yolo26n.onnx")
rknn.build(do_quantization=True, dataset="calibration.txt")
rknn.export_rknn("models/yolo26n.rknn")
```

On the board, install `rknnlite` and run the application with
`SOP_INFERENCE_BACKEND=rknn`. The current adapter assumes a static 640×640
input; adjust `RknnSession` for other input sizes.

## TensorRT export outline

On the target CUDA host:

```bash
trtexec --onnx=models/yolo26n.onnx \
        --saveEngine=models/yolo26n.engine --fp16
```

The repository currently ships the backend contract and strict-failure
behavior only. Implement the session adapter (deserialize engine, bind
buffers, execute, return the output tensor) on the CUDA host, or inject one
through `TensorRtDetector(session_factory=...)`.

## Benchmark

```bash
python scripts/benchmark.py sample.mp4 --backend rknn \
  --model models/yolo26n.rknn --backend rknn --output rknn.json
```

Reports include a `runtime` block so results can be compared with the torch
and ONNX baselines on the same video.

## Acceptance checklist (hardware)

- [ ] Measured FPS / P95 latency on the target board or GPU.
- [ ] Detection outputs align with ONNX within an agreed bbox/confidence tolerance.
- [ ] Long-run stability (thermal throttling, memory, reconnect behavior).
- [ ] Power/thermal envelope and sustained inference verified.
- [ ] Model + sidecar version recorded with the deployment.
