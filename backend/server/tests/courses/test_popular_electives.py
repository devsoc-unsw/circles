"""
Tests for GET /courses/popularElectives - "popular electives per degree".

Integration tests: they hit the live backend at 127.0.0.1:8000 and ALSO connect
to the same Mongo directly to inject a controlled user population.

Response contract (what the endpoint returns):
    {
      "programCode": "3778",
      "sampleSize": <int>,                       # setup users in this program
      "popular": [                               # electives only, top N, desc by count
          {"courseCode": "COMP3121", "count": 5, "percent": 0.83}, ...
      ]
    }

Import order matters: importing user.utility FIRST points Mongo/Redis at
localhost before any connection opens.
"""
import pytest
import requests

from server.tests.user.utility import clear, get_token, get_token_headers, insert_setup_users, make_setup_user
from server.routers.courses import MIN_POPULAR_SAMPLE, POPULAR_LIMIT
from server.routers.utility.common import get_core_courses, get_elective_courses, get_gen_eds

BASE = "http://127.0.0.1:8000"
PROGRAM = "3778"     # Computer Science
SPEC = "COMPA1"      # the CS major
SPECS = [SPEC]
# Endpoint tests need a cohort at or above the floor, or they get an empty list.
COHORT = MIN_POPULAR_SAMPLE

# Hard-coded from the COMPA1 handbook data ("Core Courses" and "Computing
# Electives"), not taken from the functions under test.
CORE = "COMP1511"
ELECTIVES = ["COMP2041", "COMP2111", "COMP3141", "COMP3311", "COMP3331", "COMP4128"]
E1, E2, E3 = ELECTIVES[:3]


def viewer_headers(program=PROGRAM, specs=None):
    """A logged-in viewer on the given degree. They opt out so they are not
    counted themselves, which keeps the expected numbers exact."""
    headers = get_token_headers(get_token())
    res = requests.post(f"{BASE}/user/setupDegreeWizard", headers=headers, json={
        "programCode": program, "startYear": 2024, "endYear": 2026,
        "specs": specs if specs is not None else SPECS, "shareCourseData": False,
    })
    assert res.status_code == 200, res.text
    return headers


def get_popular(program=PROGRAM, specs=None):
    """The endpoint always uses the caller's own saved degree."""
    return requests.get(f"{BASE}/courses/popularElectives", headers=viewer_headers(program, specs))


def by_code(body):
    """popular list -> {courseCode: entry} for easy lookup."""
    return {e["courseCode"]: e for e in body["popular"]}


# --- Classification: get_elective_courses excludes core + gen-ed -----------

def test_fixture_codes_are_classified_as_expected():
    electives = get_elective_courses(PROGRAM, SPECS)
    assert CORE in get_core_courses(PROGRAM, SPECS)
    assert CORE not in electives
    assert set(ELECTIVES) <= electives
    assert ELECTIVES == sorted(ELECTIVES)


def test_elective_set_excludes_core_and_gened():
    electives = get_elective_courses(PROGRAM, SPECS)
    cores = set(get_core_courses(PROGRAM, SPECS))
    geneds = set(get_gen_eds(PROGRAM)["courses"].keys())

    assert electives
    assert not (electives & cores)
    assert not (electives & geneds)


# --- Level A: the aggregation helper alone (raw counts) --------------------

def test_query_counts_courses_for_program():
    clear()
    insert_setup_users([make_setup_user(f"u{i}", PROGRAM, SPECS, [E1]) for i in range(6)])

    from server.routers.courses import count_program_course_frequencies
    counts, sample_size = count_program_course_frequencies(PROGRAM)

    assert sample_size == 6
    assert counts[E1] == 6


def test_query_only_counts_matching_program():
    clear()
    insert_setup_users(
        [make_setup_user(f"a{i}", PROGRAM, SPECS, [E1]) for i in range(4)]
        + [make_setup_user(f"b{i}", "3502", [], [E2]) for i in range(3)]
    )

    from server.routers.courses import count_program_course_frequencies
    counts, sample_size = count_program_course_frequencies(PROGRAM)

    assert sample_size == 4
    assert E2 not in counts


def test_query_only_counts_matching_spec():
    clear()
    insert_setup_users(
        [make_setup_user(f"s{i}", PROGRAM, SPECS, [E1]) for i in range(5)]
        + [make_setup_user(f"o{i}", PROGRAM, ["COMPD1"], [E2]) for i in range(4)]
    )

    from server.routers.courses import count_program_course_frequencies
    counts, sample_size = count_program_course_frequencies(PROGRAM, SPECS)

    # only the 5 COMPA1 students are in scope; the other spec's plans are ignored
    assert sample_size == 5
    assert counts[E1] == 5
    assert E2 not in counts

    # ...and without a spec filter, the whole program is counted
    all_counts, all_sample = count_program_course_frequencies(PROGRAM)
    assert all_sample == 9
    assert all_counts[E2] == 4


def test_query_empty_when_no_users():
    clear()

    from server.routers.courses import count_program_course_frequencies
    counts, sample_size = count_program_course_frequencies(PROGRAM)

    assert sample_size == 0
    assert counts == {}


# --- Level B: endpoint - specific courses, exact counts, ordering ----------

def test_requires_login():
    clear()
    assert requests.get(f"{BASE}/courses/popularElectives").status_code == 401


def test_old_probe_urls_are_gone():
    # Anyone could once ask about any program/spec combination.
    clear()
    headers = viewer_headers()
    assert requests.get(f"{BASE}/courses/popularElectives/{PROGRAM}/{SPEC}", headers=headers).status_code == 404


def test_uses_callers_own_degree():
    clear()
    insert_setup_users(
        [make_setup_user(f"a{i}", PROGRAM, SPECS, [E1]) for i in range(COHORT)]
        + [make_setup_user(f"b{i}", PROGRAM, ["COMPD1"], [E2]) for i in range(COHORT)]
    )
    table = by_code(get_popular().json())
    assert E1 in table
    assert E2 not in table


def test_empty_below_min_sample():
    clear()
    short = MIN_POPULAR_SAMPLE - 1
    insert_setup_users([make_setup_user(f"u{i}", PROGRAM, SPECS, [E1]) for i in range(short)])

    res = get_popular()

    assert res.status_code == 200
    body = res.json()
    assert body["sampleSize"] == 0    # below the floor even the cohort size is hidden
    assert body["popular"] == []      # one short of the floor -> nothing reported


def test_reports_once_min_sample_reached():
    clear()
    insert_setup_users([make_setup_user(f"u{i}", PROGRAM, SPECS, [E1]) for i in range(MIN_POPULAR_SAMPLE)])

    body = get_popular().json()

    assert body["sampleSize"] == MIN_POPULAR_SAMPLE
    assert by_code(body)[E1]["count"] == MIN_POPULAR_SAMPLE


def test_core_course_not_popular_even_if_everyone_takes_it():
    clear()
    insert_setup_users([make_setup_user(f"u{i}", PROGRAM, SPECS, [CORE, E1]) for i in range(COHORT)])

    table = by_code(get_popular().json())

    assert CORE not in table               # core: never popular
    assert table[E1]["count"] == COHORT    # elective: counted


def test_gen_ed_course_not_popular_even_if_everyone_takes_it():
    clear()
    gen_ed = next(iter(get_gen_eds(PROGRAM)["courses"].keys()))
    insert_setup_users([make_setup_user(f"u{i}", PROGRAM, SPECS, [gen_ed, E1]) for i in range(COHORT)])

    table = by_code(get_popular().json())

    assert gen_ed not in table        # gen-ed: never popular
    assert table[E1]["count"] == COHORT


def test_specific_counts_percentages_and_ordering():
    clear()
    # Of COHORT students: E1 placed by all but one, E2 by three, E3 by nobody.
    e1_only = COHORT - 4
    plans = (
        [[E1, E2]] * 3          # 3 users take E1 and E2
        + [[E1]] * e1_only      # the rest take only E1  -> E1 = COHORT - 1
        + [[CORE]]              # 1 user takes only a core -> still in the sample
    )
    insert_setup_users([make_setup_user(f"u{i}", PROGRAM, SPECS, plan) for i, plan in enumerate(plans)])

    body = get_popular().json()
    table = by_code(body)

    assert body["sampleSize"] == COHORT
    # exact student counts per specific elective
    assert table[E1]["count"] == COHORT - 1
    assert table[E2]["count"] == 3
    assert table[E1]["percent"] == pytest.approx((COHORT - 1) / COHORT)
    assert table[E2]["percent"] == pytest.approx(3 / COHORT)
    # E3 was placed by nobody -> specifically NOT popular
    assert E3 not in table
    # ordered by count desc -> the most-placed elective is first
    assert body["popular"][0]["courseCode"] == E1


def test_caps_at_popular_limit():
    clear()
    # One more distinct elective than the cap, so the least-placed is cut off.
    top = ELECTIVES[: POPULAR_LIMIT + 1]
    # user i places top[0..i] -> count(top[j]) = (COHORT - j), all distinct
    insert_setup_users([
        make_setup_user(f"u{i}", PROGRAM, SPECS, top[: min(i + 1, len(top))])
        for i in range(COHORT)
    ])

    body = get_popular().json()
    table = by_code(body)

    assert len(body["popular"]) == POPULAR_LIMIT
    assert table[top[0]]["count"] == COHORT      # most-placed
    assert top[POPULAR_LIMIT] not in table       # least-placed, cut off


def test_ties_break_by_course_code():
    clear()
    # Every user takes the same POPULAR_LIMIT + 1 electives: all tied.
    tied = ELECTIVES[: POPULAR_LIMIT + 1]
    insert_setup_users([make_setup_user(f"u{i}", PROGRAM, SPECS, tied) for i in range(COHORT)])

    first = [e["courseCode"] for e in get_popular().json()["popular"]]
    assert first == sorted(tied)[:POPULAR_LIMIT]
    for _ in range(3):
        assert [e["courseCode"] for e in get_popular().json()["popular"]] == first


# --- Opt-out: users who turned off data sharing are never counted ----------

def test_opted_out_users_excluded_from_counts_and_sample():
    clear()
    insert_setup_users(
        [make_setup_user(f"in{i}", PROGRAM, SPECS, [E1], share_course_data=True) for i in range(5)]
        + [make_setup_user(f"out{i}", PROGRAM, SPECS, [E1, E2], share_course_data=False) for i in range(4)]
    )

    from server.routers.courses import count_program_course_frequencies
    counts, sample_size = count_program_course_frequencies(PROGRAM, SPECS)

    assert sample_size == 5
    assert counts.get(E1) == 5
    assert E2 not in counts


def test_guest_accounts_never_counted():
    """Guests are free to make, so they must not be able to fill the group up
    to the floor and expose a single real student's plan."""
    clear()
    insert_setup_users(
        [make_setup_user("real", PROGRAM, SPECS, [E1])]
        + [{**make_setup_user(f"g{i}", PROGRAM, SPECS, []), "guest": True} for i in range(COHORT + 5)]
    )

    from server.routers.courses import count_program_course_frequencies
    counts, sample_size = count_program_course_frequencies(PROGRAM, SPECS)
    assert sample_size == 1
    assert counts[E1] == 1

    body = get_popular().json()
    assert body["sampleSize"] == 0
    assert body["popular"] == []


def test_users_without_flag_are_counted():
    """Older documents have no shareCourseData field; opt-out means they count."""
    clear()
    insert_setup_users([make_setup_user(f"legacy{i}", PROGRAM, SPECS, [E1]) for i in range(3)])

    from server.routers.courses import count_program_course_frequencies
    counts, sample_size = count_program_course_frequencies(PROGRAM, SPECS)

    assert sample_size == 3
    assert counts.get(E1) == 3


def test_opt_outs_can_drop_cohort_below_floor():
    clear()
    sharing = COHORT - 1
    insert_setup_users(
        [make_setup_user(f"in{i}", PROGRAM, SPECS, [E1]) for i in range(sharing)]
        + [make_setup_user(f"out{i}", PROGRAM, SPECS, [E1], share_course_data=False) for i in range(5)]
    )

    body = get_popular().json()
    assert body["sampleSize"] == 0
    assert body["popular"] == []


def test_opted_out_choices_do_not_affect_ranking():
    clear()
    # Sharing users prefer E1; a larger opted-out group all pick E2.
    insert_setup_users(
        [make_setup_user(f"in{i}", PROGRAM, SPECS, [E1]) for i in range(COHORT)]
        + [make_setup_user(f"out{i}", PROGRAM, SPECS, [E2], share_course_data=False) for i in range(COHORT * 2)]
    )

    body = get_popular().json()
    assert body["sampleSize"] == COHORT
    assert [e["courseCode"] for e in body["popular"]] == [E1]


# --- Core in one part of the degree, elective in another ---------------------
# Real handbook overlaps: a course that is core anywhere in the student's degree
# must never be ranked as an elective, even if another list also offers it.

def test_major_core_in_degree_wide_elective_list_is_not_elective():
    # 3154 Commerce/CS: COMP1511 is COMPZ1 core and also in "Science Electives"
    electives = get_elective_courses("3154", ["COMPZ1"])
    assert "COMP1511" not in electives
    assert "COMP3121" not in electives


def test_major_core_in_minor_elective_list_is_not_elective():
    # 3134 Commerce: FINS3623 is FINSR1 core and a FINSA2 "Prescribed Elective"
    electives = get_elective_courses("3134", ["FINSR1", "FINSA2"])
    assert "FINS3623" not in electives
    assert "FINS2624" not in electives


def test_core_with_elective_listing_never_flagged_popular():
    clear()
    # The viewer must be a valid wizard setup, so 3154 needs a Science major too
    program, specs = "3154", ["COMPZ1", "PSYCA1"]
    other = sorted(get_elective_courses(program, specs))[0]
    insert_setup_users(
        [make_setup_user(f"u{i}", program, specs, ["COMP1511", other]) for i in range(MIN_POPULAR_SAMPLE)]
    )
    res = get_popular(program, specs)
    assert res.status_code == 200
    codes = [p["courseCode"] for p in res.json()["popular"]]
    assert "COMP1511" not in codes
    assert other in codes


def test_program_level_core_without_core_in_title_is_not_elective():
    # 3502 Commerce: COMM3020 is in "Final Year Synthesis (FYS)" (typed
    # core_courses, no "core" in the title) and in a prescribed elective list.
    electives = get_elective_courses("3502", ["ACCTA1"])
    assert "COMM3020" not in electives


def test_program_level_core_never_flagged_popular():
    clear()
    program, specs = "3502", ["ACCTA1"]
    other = sorted(get_elective_courses(program, specs))[0]
    insert_setup_users(
        [make_setup_user(f"u{i}", program, specs, ["COMM3020", other]) for i in range(MIN_POPULAR_SAMPLE)]
    )
    codes = [p["courseCode"] for p in get_popular(program, specs).json()["popular"]]
    assert "COMM3020" not in codes
    assert other in codes
