"""
[S4 규칙 확인] 서버 없이 관절 좌표 JSON 만으로 쓰러짐 판정이 맞는지 미리 봄
- backend/safety/fall_rules.py 를 그대로 씀 (서버와 같은 규칙)
- 걷기(adl)는 "쓰러짐 없음", 낙상(fall)은 "쓰러짐 확정" 이 나와야 함

실행 (레포 루트에서) :
  python3 scripts/s4_rules_check.py ~/ai_vision/fall_skeletons
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend" / "safety"))
from fall_rules import FallJudge  # noqa: E402


def main():
    folder = Path(sys.argv[1]).expanduser()
    for path in sorted(folder.glob("*.json")):
        data = json.loads(path.read_text())
        judge = FallJudge()
        best, fall_at = 0, None
        for frame in data["frames"]:
            result = judge.add(frame["t"], frame["person"])
            if result is None:
                continue
            best = max(best, result["score"])
            if result["fall"]:
                fall_at = frame
                break

        if fall_at:
            print(f"{path.stem}: 쓰러짐 확정 · 프레임 {fall_at['i']} ({fall_at['t']}초)")
        else:
            print(f"{path.stem}: 쓰러짐 없음 · 가장 높은 점수 {best:.2f}")


if __name__ == "__main__":
    main()
