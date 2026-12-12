"""课程加权成绩规划命令行入口。"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict

from . import (
    GradeComponent,
    calculate_grade_plan,
    list_grade_plans,
    load_grade_plan,
    save_grade_plan,
)


def _component_spec(value: str) -> GradeComponent:
    try:
        component_id, component_values = value.split("=", 1)
        name, weight_text, score_text = component_values.rsplit(":", 2)
        weight = float(weight_text)
        score = None if score_text == "-" else float(score_text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            "成绩项目格式应为 ID=名称:权重:成绩，未出分时将成绩写为 -。"
        ) from error
    return GradeComponent(component_id, name, weight, score)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m smart_campus_assistant.grade_planner",
        description="按百分制和项目权重计算课程总评，并管理本地保存的成绩方案。",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    calculate = subparsers.add_parser("calculate", help="试算一组成绩项目")
    calculate.add_argument("--target-score", type=float, required=True, help="目标总评，范围为 0 到 100")
    calculate.add_argument(
        "--component", type=_component_spec, action="append", required=True,
        metavar="ID=名称:权重:成绩", help="可重复填写，未出分时成绩使用 -",
    )

    save = subparsers.add_parser("save", help="保存或替换一门课程的成绩方案")
    save.add_argument("--student", required=True, help="学生标识")
    save.add_argument("--course", required=True, help="课程标识")
    save.add_argument("--target-score", type=float, required=True, help="目标总评，范围为 0 到 100")
    save.add_argument(
        "--component", type=_component_spec, action="append", required=True,
        metavar="ID=名称:权重:成绩", help="可重复填写，未出分时成绩使用 -",
    )
    save.add_argument("--file", help="成绩方案 JSON 文件路径，默认使用 GRADE_PLANNER_FILE 或用户数据目录")

    show = subparsers.add_parser("show", help="查看一门课程的已保存方案")
    show.add_argument("--student", required=True, help="学生标识")
    show.add_argument("--course", required=True, help="课程标识")
    show.add_argument("--file", help="成绩方案 JSON 文件路径，默认使用 GRADE_PLANNER_FILE 或用户数据目录")

    list_saved = subparsers.add_parser("list", help="列出一名学生的已保存方案")
    list_saved.add_argument("--student", required=True, help="学生标识")
    list_saved.add_argument("--file", help="成绩方案 JSON 文件路径，默认使用 GRADE_PLANNER_FILE 或用户数据目录")

    return parser


def _plan_output(plan):
    result = None
    try:
        result = asdict(calculate_grade_plan(plan.components, plan.target_score))
    except ValueError:
        pass
    return {
        "course_id": plan.course_id,
        "target_score": plan.target_score,
        "components": [asdict(component) for component in plan.components],
        "result": result,
    }


def _print_json(value) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False))


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "calculate":
            _print_json(asdict(calculate_grade_plan(args.component, args.target_score)))
        elif args.command == "save":
            plan = save_grade_plan(
                args.student,
                args.course,
                args.component,
                args.target_score,
                path=args.file,
            )
            _print_json(_plan_output(plan))
        elif args.command == "show":
            plan = load_grade_plan(args.student, args.course, path=args.file)
            if plan is None:
                print("没有找到这份课程成绩方案。", file=sys.stderr)
                return 1
            _print_json(_plan_output(plan))
        else:
            plans = list_grade_plans(args.student, path=args.file)
            _print_json({"items": [asdict(plan) for plan in plans]})
    except (OSError, TypeError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
