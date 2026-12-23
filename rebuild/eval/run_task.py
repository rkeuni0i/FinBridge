"""업무 판단(core/task.py judge)을 실제 은행 상담 첫말로 잰다. 정답은 모델을 돌리기 전에 Claude가 정했다(12-22, 사용자 확인 전).

    .venv/Scripts/python.exe rebuild/eval/run_task.py dev|holdout     Vertex로만 부른다(AI Hub 문장)
문장은 data/rebuild/eval/task_pool.json(개발용), task_holdout.json(처음 보는 것). 둘 다 저장소 제외.
GOLD의 번호는 그 파일의 순서다. 여기 없는 번호는 용건이 애매해서 뺀 것이다. 답은 task_<이름>_result.json에 저장해 이어서 돌릴 수 있다.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "rebuild" / x) for x in ("app", "core", "eval")]
import agent  # noqa: E402,F401  사용자 환경 변수
import task  # noqa: E402

EVAL = ROOT / "data" / "rebuild" / "eval"
# tasks.yaml v3에서 선택지가 늘어 정답을 다시 정했다. 올리기는 이제 안내만 하므로 절차를 묻는 말도 limit_raise로 넣고,
# 방향이 애매한 말("이체한도 변경할 수 있나요?")과 자동이체 확인처럼 두 업무로 볼 수 있는 말은 뺐다.
GOLD = {
    "dev": ("task_pool.json", {
        "deposit_sender": [0, 2, 4, 5, 12, 14, 15, 22], "history": [9], "limit_check": [30], "limit_raise": [27, 32, 34, 36, 37, 38],
        "auto_transfer": [45, 49], "deposit_account": [51],
        "none": [6, 8, 10, 13, 16, 17, 21, 23, 24, 25, 26, 40, 44, 46, 48, 50, 53]}),
    "holdout": ("task_holdout.json", {
        "deposit_sender": [36, 39, 40, 41, 43, 44, 45, 46, 47, 48, 49], "history": [52], "limit_raise": [1, 2, 3, 4, 7, 9, 11, 13, 14, 16, 19, 21, 22, 32],
        "auto_transfer": [53], "deposit_account": [54, 57], "none": [6, 24, 30, 50, 51, 55, 58, 59]}),
}


def main() -> None:
    name = sys.argv[1]
    file, groups = GOLD[name]
    gold = {i: g for g, ids in groups.items() for i in ids}
    pool = json.loads((EVAL / file).read_text(encoding="utf-8"))
    save = EVAL / f"task_{name}_result.json"
    version = str(task.cfg()["version"])
    all_ = json.loads(save.read_text(encoding="utf-8")) if save.exists() else {}
    got = all_.setdefault(version, {})
    for i in gold:
        if str(i) not in got:
            r = task.judge(pool[i]["문장"], [], api="vertex", waits=(3, 6, 12, 20, 30, None))
            if "실패" in r:
                print("중단(이어서 돌릴 수 있음):", i, r["실패"][:120], flush=True)
                break
            got[str(i)] = {k: r[k] for k in ("업무", "확률", "초")}
            save.write_text(json.dumps(all_, ensure_ascii=False), encoding="utf-8")
    print(name, "tasks.yaml v" + version, f"{len(got)}/{len(gold)}건")
    for g, ids in groups.items():
        ids = [i for i in ids if str(i) in got]
        print(" ", g, f"{sum(got[str(i)]['업무'] == g for i in ids)}/{len(ids)}")
    for i, g in gold.items():
        if str(i) in got and got[str(i)]["업무"] != g:
            print("   ", i, g, "→", got[str(i)]["업무"], {k: round(v, 2) for k, v in got[str(i)]["확률"].items()})


if __name__ == "__main__":
    main()
