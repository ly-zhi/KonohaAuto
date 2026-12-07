from __future__ import annotations

import json
import random
import time
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .perception import Detector, Observation, SceneLibrary, observe



@dataclass
class Step:
    target: str | list[str]
    action: str
    element: dict | None = None
    expect: str | list[str] | None = None
    timeout: float = 8.0
    retry: int = 2


@dataclass
class Task:
    id: str
    name: str
    steps: list[Step]
    max_attempts: int = 3
    max_duration: float = 300.0
    on_fail: str = "skip"


def load_tasks(path: str | Path) -> list[Task]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    out = []
    for t in data.get("tasks", []):
        steps = [Step(
            target=s.get("target", []),
            action=s.get("action", "tap"),
            element=s.get("element"),
            expect=s.get("expect"),
            timeout=float(s.get("timeout", 8)),
            retry=int(s.get("retry", 2)),
        ) for s in t.get("steps", [])]
        out.append(Task(t["id"], t.get("name", t["id"]), steps,
                        int(t.get("max_attempts", 3)),
                        float(t.get("max_duration", 300)),
                        t.get("on_fail", "skip")))
    return out



class SafetyStop(Exception):
    pass


class Runner:
    PAYWALL_SCENES = {"paywall", "recharge", "recruit", "shop_pay"}
    FATAL_SCENES = {"verify_challenge", "maintenance", "update_notice"}

    def __init__(self, device, detector: Detector, scenes: SceneLibrary,
                 ocr=None, dry_run: bool = True, log_dir: str = "logs"):
        self.dev = device
        self.det = detector
        self.scenes = scenes
        self.ocr = ocr
        self.dry_run = dry_run
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.history: list[str] = []
        self.fail_count = 0


    def look(self) -> Observation:
        frame = self.dev.grab()
        dets = self.det.detect(frame.image)
        if self.ocr is not None:
            items = self.ocr.read(frame.image)
            self.det.attach_text(dets, items)
        obs = observe(dets, self.scenes, self.history)
        self.history.append(obs.scene_id)
        return obs


    def guard(self, obs: Observation) -> None:
        if obs.scene_id in self.FATAL_SCENES:
            raise SafetyStop(f"命中致命场景: {obs.scene_id}")
        if obs.scene_id in self.PAYWALL_SCENES:
            raise SafetyStop(f"误入付费页: {obs.scene_id}")


    def _act(self, step: Step, obs: Observation) -> None:
        if step.action == "back":
            self.dev.back()
            return
        if step.action == "swipe":
            self.dev.swipe(640, 500, 640, 250, 400)
            return

        if not step.element:
            raise ValueError(f"step action=tap 但未指定 element: {step}")
        name = step.element.get("name")
        txt = step.element.get("text_contains")
        d = obs.find(name, txt)
        if d is None:
            raise LookupError(f"当前画面未找到元素 {name}(text={txt})")
        cx, cy = d.center
        jx, jy = random.uniform(-3, 3), random.uniform(-3, 3)
        if not self.dry_run:
            self.dev.tap(cx + jx, cy + jy)
        time.sleep(random.uniform(0.35, 0.75))


    def _wait_expect(self, expect: str | list[str], timeout: float) -> Observation | None:
        expect_set = {expect} if isinstance(expect, str) else set(expect)
        t0 = time.time()
        while time.time() - t0 < timeout:
            obs = self.look()
            if obs.scene_id in expect_set:
                return obs
            time.sleep(0.25)
        return None


    def run_step(self, step: Step) -> bool:
        for attempt in range(step.retry + 1):
            obs = self.look()
            self.guard(obs)
            targets = {step.target} if isinstance(step.target, str) else set(step.target)
            if targets and obs.scene_id not in targets:

                return False
            try:
                self._act(step, obs)
            except LookupError:
                return False
            if step.expect is None:
                return True
            if self._wait_expect(step.expect, step.timeout):
                return True
        return False


    def run_task(self, task: Task, progress: dict | None = None) -> bool:
        start = time.time()
        idx = int((progress or {}).get(task.id, 0))
        for i in range(idx, len(task.steps)):
            if time.time() - start > task.max_duration:
                print(f"[timeout] {task.id} 超时")
                break
            step = task.steps[i]
            ok = self.run_step(step)
            print(f"  step {i + 1}/{len(task.steps)} {'OK' if ok else 'FAIL'} "
                  f"[{step.action}] -> {step.expect}")
            if not ok:
                self.fail_count += 1
                if self.fail_count >= 5:
                    raise SafetyStop("全局失败预算耗尽（5 次）")
                return False
            if progress is not None:
                progress[task.id] = i + 1
                (self.log_dir / "progress.json").write_text(
                    json.dumps(progress, ensure_ascii=False), encoding="utf-8")
        return True


    def run_all(self, tasks: list[Task]) -> list[dict]:
        progress_path = self.log_dir / "progress.json"
        progress = json.loads(progress_path.read_text(encoding="utf-8")) \
            if progress_path.exists() else {}
        report = []
        for t in tasks:
            print(f"[task] {t.id} {t.name}")
            try:
                ok = self.run_task(t, progress)
            except SafetyStop:
                raise
            except Exception as e:
                print(f"  [error] {type(e).__name__}: {e}")
                ok = False
            report.append({"id": t.id, "ok": ok})
            if not ok and t.on_fail == "abort":
                break
        (self.log_dir / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return report
