""" an autoplanning solver which takes in courses and spits a plan """
from pprint import pprint
from typing import Tuple

from algorithms.objects.course import Course
from algorithms.objects.user import User
from ortools.sat.python import cp_model  # type: ignore

# Inspired by AbdallahS's code here: https://github.com/AbdallahS/planner
# with help from Martin and MJ :)

# TODO (semester): remove hard coded 4 terms
def terms_between(start: Tuple[int, int], end: Tuple[int, int]):
    return (end[0] - start[0]) * 4 + end[1] - start[1]

def map_var_to_course(courses: list[Course], var: cp_model.IntVar):
    return [course for course in courses if course.name == var.name][0]

def map_course_to_var(course: Course, variables: list[cp_model.IntVar]):
    return [variable for variable in variables if course.name == variable.name][0]

def convert_to_term_year(number: int, start: Tuple[int, int]):
    return (number // 4 + start[0], number % 4 + start[1])


class AutoplanInfeasibleError(ValueError):
    """The user's courses cannot fit the requested terms. The message is user-facing."""


class AutoplanSolverError(RuntimeError):
    """The solver failed for a reason that is not the user's fault (a bug in the model)."""


def _term_label(number: int, start: Tuple[int, int]) -> str:
    year, term = convert_to_term_year(number, start)
    return f"{year} T{term}"


def _join(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return f"{', '.join(items[:-1])} and {items[-1]}"


def _is_are(items: list[str]) -> str:
    return "is" if len(items) == 1 else "are"


def diagnose_infeasibility(courses: list[Course], start: Tuple[int, int], end: Tuple[int, int], uoc_max: list[int]) -> list[str]:
    """
    Cheap checks for the common reasons a plan cannot exist, run before the solver.
    Returns user-facing sentences that name the courses and terms involved; empty if none apply.
    """
    # pylint: disable=too-many-locals
    problems: list[str] = []
    last_index = terms_between(start, end)
    end_label = _term_label(last_index, start)

    def capacity(index: int) -> int:
        return uoc_max[index] if 0 <= index < len(uoc_max) else 0

    def locked_index(course: Course) -> int:
        return course.term_domain(start, end)[0][0]

    locked = [course for course in courses if course.locked is not None]
    unlocked = [course for course in courses if course.locked is None]

    # 1. planned (locked) courses that sit outside the planning window
    out_of_range = sorted({course.name for course in locked if not 0 <= locked_index(course) <= last_index})
    if out_of_range:
        problems.append(
            f"{_join(out_of_range)} {_is_are(out_of_range)} already planned after {end_label}. "
            "Choose a later end term or move them earlier."
        )

    # 2. terms already over their limit because of planned courses
    locked_uoc: dict[int, int] = {}
    for course in locked:
        locked_uoc[locked_index(course)] = locked_uoc.get(locked_index(course), 0) + course.uoc
    for index, uoc in sorted(locked_uoc.items()):
        if 0 <= index <= last_index and uoc > capacity(index):
            summer_off = " (Summer term is turned off.)" if capacity(index) == 0 and index % 4 == 0 else ""
            problems.append(
                f"{_term_label(index, start)} already has {uoc} UOC planned "
                f"but its limit is {capacity(index)} UOC.{summer_off}"
            )

    # 3. unplanned courses with no usable offering before the end term
    not_offered: list[str] = []
    no_room: list[str] = []
    for course in unlocked:
        if course.name in not_offered or course.name in no_room:
            continue  # multiterm courses appear more than once
        offerings = [low for low, _ in course.term_domain(start, end)]
        if not offerings:
            not_offered.append(course.name)
        elif all(capacity(index) < course.uoc for index in offerings):
            no_room.append(course.name)
    if not_offered:
        problems.append(f"{_join(not_offered)} {_is_are(not_offered)} not offered in any term up to {end_label}.")
    if no_room:
        problems.append(
            f"{_join(no_room)} {_is_are(no_room)} only offered in terms with no room "
            "(often Summer term while it is turned off)."
        )

    # 4. not enough total UOC capacity
    total_uoc = sum(course.uoc for course in courses)
    total_capacity = sum(capacity(index) for index in range(last_index + 1))
    if total_uoc > total_capacity:
        problems.append(
            f"There are {total_uoc} UOC of courses to fit but only {total_capacity} UOC of room up to {end_label}."
        )

    return problems

def autoplan(courses: list[Course], user: User, start: Tuple[int, int], end: Tuple[int, int], uoc_max: list[int]) -> list[Tuple[str, Tuple[int, int]]]:
    """
    given a list of courses, we will fill our terms in a valid ordering.
    locked courses are included as fixed constraints.
    we will enforce that:
        - the course must be offered in that term
        - duplicate courses (usually only multiterm courses) must be taken consecutively
        - the UOC max for each term is adhered to (no overloading, and the user should be allowed to manipulate this)
        - the prerequisites are respected.
    """
    # pylint: disable=too-many-locals
    problems = diagnose_infeasibility(courses, start, end, uoc_max)
    if problems:
        raise AutoplanInfeasibleError(" ".join(problems))

    model = cp_model.CpModel()
    # 1. enforces terms
    variables = [model.new_int_var_from_domain(cp_model.Domain.from_intervals(course.term_domain(start, end)), course.name) for course in courses]
    # 2. if any courses are named the same, then they must be taken consecutively
    possible_course_dupes = [course.name for course in courses if course.locked is None]
    duplicate_courses = set(c for c in possible_course_dupes if possible_course_dupes.count(c) > 1)
    for dupe in duplicate_courses:
        matched_courses = [variable for variable in variables if variable.name == dupe]
        for match, next_match in zip(matched_courses, matched_courses[1:]):
            model.add(match + 1 == next_match)

    # 3. set max UOC for a term
    for index, m in enumerate(uoc_max):
        boolean_indexes = []
        for v in variables:
            # b is a 'channeling constraint'. This is done to fill the resovoir only *if* the course is in that given term
            # https://developers.google.com/optimization/cp/channeling
            b = model.new_bool_var('hi')
            model.add(v == index).only_enforce_if(b)
            model.add(v != index).only_enforce_if(b.Not())
            boolean_indexes.append(b)
        # if the course is in term 'index', only allow 0 to m UOC to exist in that term.
        model.add_reservoir_constraint_with_active(
            variables,
            list(map_var_to_course(courses, var).uoc for var in variables),  # this fills the resovoir by UoC units if active
            boolean_indexes,  # a course is only active if in term 'index'
            0,
            m  # uoc_max
        )

    # 4. enforce prereqs, only if not locked by user
    for course in courses:
        if course.locked is not None:
            continue

        # this is the responsibility of the condition class to generate prereq model.
        course.condition.condition_to_model(
            model,
            user,
            list((variable, map_var_to_course(courses, variable)) for variable in variables),
            map_course_to_var(course, variables)
        )
    solver = cp_model.CpSolver()
    status = solver.solve(model)
    if status == cp_model.INFEASIBLE:
        raise AutoplanInfeasibleError(
            f"Your unplanned courses can't all fit by {_term_label(terms_between(start, end), start)} "
            "once prerequisites, term offerings and per-term UOC limits are taken into account. "
            "Try a later end term, turning on Summer term, or moving some planned courses."
        )
    if status not in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
        raise AutoplanSolverError(f"autoplan solver returned {solver.status_name(status)}")
    return [(variable.name, convert_to_term_year(solver.value(variable), start)) for variable in variables]


if __name__ == '__main__':
    from server.routers.model import CONDITIONS

    pprint(autoplan(
        [
            Course("MATH1141", CONDITIONS["MATH1141"], 65, 6, {2020: [1, 3], 2021: [1, 3], 2022: [1, 3]}),
            Course("MATH1081", CONDITIONS["MATH1081"], 65, 6, {2020: [1, 2, 3], 2021: [1, 2, 3], 2022: [1, 2, 3]}),
            Course("COMP1511", CONDITIONS["COMP1511"], 65, 6, {2020: [1, 2, 3], 2021: [1, 2, 3], 2022: [1, 2, 3]}),
            Course("COMP2521", CONDITIONS["COMP2521"], 65, 6, {2020: [2, 3], 2021: [2, 3], 2022: [2, 3]}),
            Course("COMP2041", CONDITIONS["COMP2041"], 65, 6, {2020: [2], 2021: [2], 2022: [2]}),
            Course("COMP1531", CONDITIONS["COMP1531"], 65, 6, {2020: [1, 3], 2021: [1, 3], 2022: [1, 3]}),
            Course("COMP1521", CONDITIONS["COMP1521"], 65, 6, {2020: [1, 2], 2021: [1, 2], 2022: [1, 2]}),
            Course("ENGG2600", CONDITIONS["ENGG2600"], 65, 2, {2020: [1, 2, 3], 2021: [1, 2, 3], 2022: [1, 2, 3]}),
            Course("ENGG2600", CONDITIONS["ENGG2600"], 65, 2, {2020: [1, 2, 3], 2021: [1, 2, 3], 2022: [1, 2, 3]}),
            Course("ENGG2600", CONDITIONS["ENGG2600"], 65, 2, {2020: [1, 2, 3], 2021: [1, 2, 3], 2022: [1, 2, 3]}),
            Course("COMP2511", CONDITIONS["COMP2511"], 65, 6, {2020: [2, 3], 2021: [2, 3], 2022: [2, 3]}),
            Course("MATH1241", CONDITIONS["MATH1141"], 65, 6, {2020: [2, 3], 2021: [2, 3], 2022: [2, 3]}),
            Course("MATH3411", CONDITIONS["MATH3411"], 65, 6, {2020: [3], 2021: [3], 2022: [3]}),
            Course("COMP3411", CONDITIONS["COMP3411"], 65, 6, {2020: [3], 2021: [3], 2022: [0]}),
            Course("COMP6841", CONDITIONS["COMP6841"], 65, 6, {2020: [1], 2021: [1], 2022: [1]}),
            Course("COMP3231", CONDITIONS["COMP3231"], 65, 6, {2020: [1], 2021: [1], 2022: [1]}),
            Course("COMP3141", CONDITIONS["COMP3141"], 65, 6, {2020: [2], 2021: [2], 2022: [2]}),
            Course("COMP3121", CONDITIONS["COMP3121"], 65, 6, {2020: [2, 3], 2021: [2, 3], 2022: [2, 3]}),
            Course("COMP3131", CONDITIONS["COMP3131"], 65, 6, {2020: [1], 2021: [1], 2022: [1]}),
            Course("COMP4141", CONDITIONS["COMP4141"], 65, 6, {2020: [1], 2021: [1], 2022: [1]}),
            Course("COMP3311", CONDITIONS["COMP3311"], 65, 6, {2020: [1, 2, 3], 2021: [1, 2, 3], 2022: [1, 2, 3]}),
            Course("ARTS1360", CONDITIONS["ARTS1360"], 65, 6, {2020: [2], 2021: [2], 2022: [2]}),
        ],
        User({
            "program": "3778",
            "specialisations" : ["COMPA1"],
            "courses": {}
        }),
        (2020, 0),
        (2023, 3),
        [12, 20, 20, 20, 12, 20, 20, 20, 10, 20, 20, 20]
    ))
