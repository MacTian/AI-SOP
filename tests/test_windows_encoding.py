"""UTF-8 persistence regressions for non-UTF-8 Windows locales."""

from pathlib import Path

from backend.api import yolo_training
from backend.sop.schema import SopDefinition, SopStep, StepRule
from backend.sop.sop_manager import SopManager


def test_sop_manager_roundtrips_chinese_with_utf8_bytes(tmp_path):
    manager = SopManager(sop_dir=str(tmp_path))
    sop = SopDefinition(
        sop_id="cn_process",
        name="电子组装——中文名称",
        description="含中文与全角标点的 UTF-8 描述",
        steps=[
            SopStep(
                step_id="s1",
                name="准备物料",
                description="取出螺丝刀和电路板",
                order=0,
                rule=StepRule(
                    expected_objects=["person", "tool"],
                    expected_actions=["prepare_materials"],
                ),
            )
        ],
    )

    manager.save(sop)
    path = tmp_path / "cn_process.yaml"
    raw = path.read_bytes()
    assert raw.decode("utf-8")
    assert raw.startswith(b"sop_id:") or raw.startswith(b'"sop_id"')

    loaded = manager.load("cn_process")
    assert loaded.name == sop.name
    assert loaded.description == sop.description
    assert loaded.steps[0].description == "取出螺丝刀和电路板"


def test_yolo_training_reads_utf8_class_names_on_gbk_windows(tmp_path):
    dataset = tmp_path / "dataset"
    labels = dataset / "labels"
    labels.mkdir(parents=True)
    (dataset / "classes.txt").write_text(
        "操作员\n螺丝刀\n电路板\n",
        encoding="utf-8",
    )
    (labels / "sample.txt").write_text(
        "0 0.5 0.5 0.2 0.2\n1 0.4 0.4 0.1 0.1\n",
        encoding="utf-8",
    )

    names, needs_remap = yolo_training._detect_classes(dataset, labels)

    assert names == ["操作员", "螺丝刀", "电路板"]
    assert needs_remap is False
