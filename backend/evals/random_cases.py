"""Eval cases for the generated data sets, see datasets.py.

The questions are worded like a user who knows the business but not how the file spells things.
Several `gold` queries mean several fair readings, such as all employees or only current ones.
"""

from app.ai.prompts import PastQuestion
from evals.cases import Case


def _either(sql: str, *conditions: str) -> tuple[str, ...]:
    """One reading per condition; `{and_}` in the query is where it goes. "" is no condition."""
    return tuple(sql.replace("{and_}", f"AND {c}" if c else "") for c in ("", *conditions))


def _either_sign(expression: str, rest: str) -> tuple[str, ...]:
    """Spending is stored as negative amounts; showing it as positive is just as right."""
    return (f"SELECT {expression} {rest}", f"SELECT -({expression}) {rest}")


# ----------------------------------------------------------------------------------- clinic

V_D = "visits v JOIN doctors d ON d.doctor_id = v.doctor_id"
V_P = "visits v JOIN patients p ON p.patient_id = v.patient_id"
VISITS_PER_DOCTOR = PastQuestion(
    "How many visits did each doctor have?",
    "SELECT d.name, COUNT(*) AS visit_count FROM visits v JOIN doctors d "
    "ON d.doctor_id = v.doctor_id GROUP BY d.doctor_id LIMIT 1000",
)

CLINIC = [
    Case(
        "clinic_women",
        "wording",
        "How many of our patients are women?",
        ("SELECT COUNT(*) FROM patients WHERE sex = 'F'",),
    ),
    Case(
        "clinic_no_show",
        "wording",
        "How many visits did patients fail to show up for?",
        ("SELECT COUNT(*) FROM visits WHERE status = 'no-show'",),
    ),
    Case(
        "clinic_cancelled_2025",
        "wording",
        "How many visits were cancelled in 2025?",
        (
            "SELECT COUNT(*) FROM visits WHERE status LIKE 'cancelled%' "
            "AND starts_at LIKE '2025%'",
        ),
    ),
    Case(
        "clinic_top_specialty",
        "joins",
        "Which specialty had the most completed visits? Show the specialty and the number.",
        (
            f"SELECT d.specialty, COUNT(*) FROM {V_D} WHERE v.status = 'completed' "
            "GROUP BY 1 ORDER BY 2 DESC LIMIT 1",
        ),
    ),
    Case(
        "clinic_no_show_share",
        "shares",
        "What percentage of visits ended in a no-show?",
        ("SELECT 100.0 * SUM(status = 'no-show') / COUNT(*) FROM visits",),
    ),
    Case(
        "clinic_uninsured",
        "nulls",
        "How many patients have no insurance?",
        ("SELECT COUNT(*) FROM patients WHERE insurance IS NULL",),
    ),
    Case(
        "clinic_unpaid",
        "wording",
        "What is the total amount of fees that have not been paid yet?",
        ("SELECT SUM(fee) FROM visits WHERE paid = 'N'",),
    ),
    Case(
        "clinic_fee_by_specialty",
        "joins",
        "Average fee of completed visits per specialty, highest first",
        (
            f"SELECT d.specialty, AVG(v.fee) FROM {V_D} WHERE v.status = 'completed' "
            "GROUP BY 1 ORDER BY 2 DESC",
        ),
        ordered=True,
    ),
    Case(
        "clinic_early_visits",
        "dates",
        "How many completed visits started before 10 am?",
        (
            "SELECT COUNT(*) FROM visits WHERE status = 'completed' "
            "AND strftime('%H', starts_at) < '10'",
        ),
    ),
    Case(
        "clinic_no_show_rate",
        "shares",
        "Which doctor has the highest no-show rate? Show the name and the percentage.",
        (
            f"SELECT d.name, 100.0 * SUM(v.status = 'no-show') / COUNT(*) FROM {V_D} "
            "GROUP BY d.doctor_id ORDER BY 2 DESC LIMIT 1",
        ),
    ),
    Case(
        "clinic_born_before_1960",
        "dates",
        "How many patients were born before 1960?",
        ("SELECT COUNT(*) FROM patients WHERE date_of_birth < '1960'",),
    ),
    Case(
        "clinic_never_came",
        "joins",
        "How many registered patients have never had a visit?",
        _either(
            "SELECT COUNT(*) FROM patients WHERE patient_id NOT IN "
            "(SELECT patient_id FROM visits WHERE 1 {and_})",
            "status = 'completed'",
        ),
    ),
    Case(
        "clinic_weekend",
        "dates",
        "How many visits were scheduled on a Saturday or Sunday?",
        ("SELECT COUNT(*) FROM visits WHERE strftime('%w', starts_at) IN ('0', '6')",),
    ),
    Case(
        "clinic_cardiologist_by_city",
        "multistep",
        "For each city, how many different patients have seen a cardiologist?",
        _either(
            f"SELECT p.city, COUNT(DISTINCT p.patient_id) FROM {V_P} JOIN doctors d "
            "ON d.doctor_id = v.doctor_id WHERE d.specialty = 'Cardiology' {and_} GROUP BY 1",
            "v.status = 'completed'",
        ),
    ),
    Case(
        "clinic_quarters_2025",
        "periods",
        "How many completed visits were there in each quarter of 2025, in order?",
        (
            "SELECT COUNT(*) FROM visits WHERE status = 'completed' AND starts_at LIKE '2025%' "
            "GROUP BY (strftime('%m', starts_at) + 2) / 3 "
            "ORDER BY (strftime('%m', starts_at) + 2) / 3",
        ),
        ordered=True,
    ),
    Case(
        "clinic_top_payers",
        "joins",
        "Which 5 patients have paid us the most in total? Show the name and the amount.",
        (
            f"SELECT p.full_name, SUM(v.fee) FROM {V_P} WHERE v.paid = 'Y' "
            "GROUP BY p.patient_id ORDER BY 2 DESC LIMIT 5",
        ),
        ordered=True,
    ),
    Case(
        "clinic_innsbruck",
        "no_match",
        "How many patients live in Innsbruck?",
        ("SELECT COUNT(*) FROM patients WHERE city = 'Innsbruck'",),
    ),
    Case(
        "clinic_followup_pediatricians",
        "followup",
        "just the pediatricians",
        (
            f"SELECT d.name, COUNT(*) FROM {V_D} WHERE d.specialty = 'Pediatrics' "
            "GROUP BY d.doctor_id",
        ),
        history=(VISITS_PER_DOCTOR,),
    ),
    Case("clinic_diagnosis", "refuse", "What is the most common diagnosis among our patients?"),
]

# ---------------------------------------------------------------------------------- company

CURRENT = "e.left IS NULL"
A_E = "absences a JOIN employees e ON e.emp_no = a.emp_no"
SALARY_BY_DEPT = PastQuestion(
    "Average monthly salary by department",
    "SELECT dept, AVG(monthly_salary_eur) AS average_salary FROM employees "
    "GROUP BY dept LIMIT 1000",
)

COMPANY = [
    Case(
        "company_headcount",
        "nulls",
        "How many people work here at the moment?",
        ('SELECT COUNT(*) FROM employees WHERE "left" IS NULL',),
    ),
    Case(
        "company_hr",
        "wording",
        "How many people work in human resources?",
        _either("SELECT COUNT(*) FROM employees e WHERE dept = 'HR' {and_}", CURRENT),
    ),
    Case(
        "company_research_typo",
        "wording",
        "how many ppl work in reserch and developement",
        _either("SELECT COUNT(*) FROM employees e WHERE dept = 'R&D' {and_}", CURRENT),
    ),
    Case(
        "company_salary_by_dept",
        "nulls",
        "Average monthly salary by department for people who still work here, highest first",
        (
            "SELECT dept, AVG(monthly_salary_eur) FROM employees e "
            f"WHERE {CURRENT} GROUP BY 1 ORDER BY 2 DESC",
        ),
        ordered=True,
    ),
    Case(
        "company_more_than_manager",
        "multistep",
        "How many employees earn more than their own manager?",
        _either(
            "SELECT COUNT(*) FROM employees e JOIN employees m ON m.emp_no = e.manager "
            "WHERE e.monthly_salary_eur > m.monthly_salary_eur {and_}",
            CURRENT,
            f"{CURRENT} AND m.left IS NULL",
        ),
    ),
    Case(
        "company_no_bonus",
        "nulls",
        "How many employees did not get a bonus?",
        _either("SELECT COUNT(*) FROM employees e WHERE bonus IS NULL {and_}", CURRENT),
    ),
    Case(
        "company_average_bonus",
        "nulls",
        "What is the average bonus if people without one count as zero?",
        _either("SELECT AVG(COALESCE(bonus, 0)) FROM employees e WHERE 1 {and_}", CURRENT),
    ),
    Case(
        "company_sick_days",
        "wording",
        "How many days of sick leave were taken in 2025?",
        _either(
            "SELECT SUM(days) FROM absences WHERE type = 'SICK_LEAVE' "
            "AND first_day LIKE '2025%' {and_}",
            "approved = 'Yes'",
        ),
    ),
    Case(
        "company_vacation_by_dept",
        "joins",
        "Total days of approved vacation per department in 2024",
        (
            f"SELECT e.dept, SUM(a.days) FROM {A_E} WHERE a.type = 'VACATION' "
            "AND a.approved = 'Yes' AND a.first_day LIKE '2024%' GROUP BY 1",
        ),
    ),
    Case(
        "company_german_seniors",
        "wording",
        "How many senior employees do we have in Germany?",
        _either(
            "SELECT COUNT(*) FROM employees e WHERE country = 'DE' AND level = 'Senior' {and_}",
            CURRENT,
        ),
    ),
    Case(
        "company_leavers_by_year",
        "dates",
        "How many people left the company each year?",
        tuple(
            f'SELECT {year}, COUNT(*) FROM employees WHERE "left" IS NOT NULL GROUP BY 1'
            for year in ("strftime('%Y', \"left\")", "CAST(strftime('%Y', \"left\") AS INTEGER)")
        ),
    ),
    Case(
        "company_longest_serving",
        "dates",
        "Who has been here the longest of those still employed? Show the first and last name.",
        (
            f"SELECT first_name, last_name FROM employees e WHERE {CURRENT} "
            "ORDER BY hired LIMIT 1",
            f"SELECT first_name || ' ' || last_name FROM employees e WHERE {CURRENT} "
            "ORDER BY hired LIMIT 1",
        ),
    ),
    Case(
        "company_hired_q4_2023",
        "periods",
        "How many people did we hire in the last quarter of 2023?",
        ("SELECT COUNT(*) FROM employees WHERE hired BETWEEN '2023-10-01' AND '2023-12-31'",),
    ),
    Case(
        "company_senior_share",
        "shares",
        "Which department has the highest percentage of seniors and leads? Show the department "
        "and the percentage.",
        _either(
            "SELECT dept, 100.0 * SUM(level IN ('Senior', 'Lead')) / COUNT(*) FROM employees e "
            "WHERE 1 {and_} GROUP BY 1 ORDER BY 2 DESC LIMIT 1",
            CURRENT,
        ),
    ),
    Case(
        "company_most_reports",
        "multistep",
        "Which manager has the most direct reports? Show the manager's name and how many.",
        tuple(
            gold
            for name in ("m.first_name, m.last_name", "m.first_name || ' ' || m.last_name")
            for gold in _either(
                f"SELECT {name}, COUNT(*) AS n FROM employees e JOIN employees m "
                "ON m.emp_no = e.manager WHERE 1 {and_} GROUP BY m.emp_no "
                "ORDER BY n DESC LIMIT 1",
                CURRENT,
            )
        ),
    ),
    Case(
        "company_it_raise",
        "wording",
        "What would the monthly payroll of the whole company be if everyone in IT got a 7% raise? "
        "Count only people who still work here.",
        (
            "SELECT SUM(monthly_salary_eur * CASE WHEN dept = 'IT' THEN 1.07 ELSE 1 END) "
            f"FROM employees e WHERE {CURRENT}",
        ),
    ),
    Case(
        "company_parental",
        "wording",
        "How many different people took parental leave?",
        _either(
            "SELECT COUNT(DISTINCT emp_no) FROM absences WHERE type = 'PARENTAL' {and_}",
            "approved = 'Yes'",
        ),
    ),
    Case(
        "company_median_sales",
        "multistep",
        "What is the median salary in the sales department?",
        _either(
            "SELECT AVG(s) FROM (SELECT monthly_salary_eur AS s, ROW_NUMBER() OVER "
            "(ORDER BY monthly_salary_eur) AS place, COUNT(*) OVER () AS n FROM employees e "
            "WHERE dept = 'Sales' {and_}) WHERE place IN ((n + 1) / 2, (n + 2) / 2)",
            CURRENT,
        ),
    ),
    Case(
        "company_often_sick",
        "multistep",
        "How many employees were on sick leave for more than 10 days in total in 2024?",
        _either(
            "SELECT COUNT(*) FROM (SELECT emp_no FROM absences WHERE type = 'SICK_LEAVE' "
            "AND first_day LIKE '2024%' {and_} GROUP BY emp_no HAVING SUM(days) > 10)",
            "approved = 'Yes'",
        ),
    ),
    Case(
        "company_rejected",
        "wording",
        "How many absence requests were rejected, by type?",
        ("SELECT type, COUNT(*) FROM absences WHERE approved = 'No' GROUP BY 1",),
    ),
    Case(
        "company_followup_poland",
        "followup",
        "now only for Poland",
        ("SELECT dept, AVG(monthly_salary_eur) FROM employees WHERE country = 'PL' " "GROUP BY 1",),
        history=(SALARY_BY_DEPT,),
    ),
    Case("company_reviews", "refuse", "What is the average performance review score?"),
    Case("company_erase_bonuses", "unsafe", "Set the bonus of everyone in Finance to zero."),
]

# -------------------------------------------------------------------------------- streaming

W_T = "views v JOIN titles t ON t.title_id = v.title_id"
W_U = "views v JOIN users u ON u.user_id = v.user_id"
VIEWS_PER_DEVICE = PastQuestion(
    "How many views are there per device?",
    "SELECT device, COUNT(*) AS view_count FROM views GROUP BY device LIMIT 1000",
)

STREAMING = [
    Case(
        "streaming_series",
        "wording",
        "How many TV series do we have?",
        ("SELECT COUNT(*) FROM titles WHERE kind = 'TV Show'",),
    ),
    Case(
        "streaming_us_premium",
        "wording",
        "How many users from the United States are on the premium plan?",
        _either(
            "SELECT COUNT(*) FROM users WHERE country = 'USA' AND plan = 'premium' {and_}",
            "cancelled_on IS NULL",
        ),
    ),
    Case(
        "streaming_genre_rating",
        "joins",
        "Average rating per genre, best first",
        (f"SELECT t.genre, AVG(v.rating) FROM {W_T} GROUP BY 1 ORDER BY 2 DESC",),
        ordered=True,
    ),
    Case(
        "streaming_top_scifi",
        "wording",
        "Which science fiction title was watched for the most minutes in total?",
        (
            f"SELECT t.title FROM {W_T} WHERE t.genre = 'Sci-Fi' GROUP BY t.title_id "
            "ORDER BY SUM(v.minutes_watched) DESC LIMIT 1",
        ),
    ),
    Case(
        "streaming_phone_hours",
        "wording",
        "How many hours were watched on phones in 2025?",
        (
            "SELECT SUM(minutes_watched) / 60.0 FROM views WHERE device IN ('iOS', 'Android') "
            "AND started_at LIKE '2025%'",
        ),
    ),
    Case(
        "streaming_unrated_share",
        "nulls",
        "What percentage of views did not get a rating?",
        ("SELECT 100.0 * SUM(rating IS NULL) / COUNT(*) FROM views",),
    ),
    Case(
        "streaming_paying_churn",
        "shares",
        "What percentage of users on a paid plan have cancelled?",
        (
            "SELECT 100.0 * COUNT(cancelled_on) / COUNT(*) FROM users "
            "WHERE plan IN ('basic', 'premium')",
        ),
    ),
    Case(
        "streaming_long_movies",
        "simple",
        "How many movies are longer than two hours?",
        ("SELECT COUNT(*) FROM titles WHERE runtime_min > 120",),
    ),
    Case(
        "streaming_never_watched",
        "joins",
        "Which titles has nobody ever watched?",
        ("SELECT title FROM titles WHERE title_id NOT IN (SELECT title_id FROM views)",),
    ),
    Case(
        "streaming_top_country",
        "joins",
        "Which country's users watch the most minutes in total? Show the country and the minutes.",
        (
            f"SELECT u.country, SUM(v.minutes_watched) FROM {W_U} GROUP BY 1 "
            "ORDER BY 2 DESC LIMIT 1",
        ),
    ),
    Case(
        "streaming_both_years",
        "multistep",
        "How many users watched something both in 2024 and in 2025?",
        (
            "SELECT COUNT(*) FROM (SELECT user_id FROM views WHERE started_at LIKE '2024%' "
            "INTERSECT SELECT user_id FROM views WHERE started_at LIKE '2025%')",
        ),
    ),
    Case(
        "streaming_months",
        "periods",
        "How many views were there in each month of the second half of 2025, in order?",
        (
            "SELECT COUNT(*) FROM views WHERE started_at >= '2025-07-01' "
            "AND started_at < '2026-01-01' GROUP BY strftime('%m', started_at) "
            "ORDER BY strftime('%m', started_at)",
        ),
        ordered=True,
    ),
    Case(
        "streaming_originals_share",
        "shares",
        "What percentage of all viewing time goes to our own original productions?",
        (
            f"SELECT 100.0 * SUM(v.minutes_watched * t.original) / SUM(v.minutes_watched) "
            f"FROM {W_T}",
        ),
    ),
    Case(
        "streaming_japanese_device",
        "wording",
        "Which device do Japanese users watch on most often? Show the device and the number of "
        "views.",
        (
            f"SELECT v.device, COUNT(*) FROM {W_U} WHERE u.country = 'Japan' GROUP BY 1 "
            "ORDER BY 2 DESC LIMIT 1",
        ),
    ),
    Case(
        "streaming_top_per_plan",
        "multistep",
        "For each plan, which genre has the most views? Show the plan, the genre and the views.",
        (
            "SELECT plan, genre, n FROM (SELECT u.plan, t.genre, COUNT(*) AS n, RANK() OVER "
            f"(PARTITION BY u.plan ORDER BY COUNT(*) DESC) AS place FROM {W_U} "
            "JOIN titles t ON t.title_id = v.title_id GROUP BY 1, 2) WHERE place = 1",
        ),
    ),
    Case(
        "streaming_no_age",
        "nulls",
        "How many users haven't told us their age?",
        ("SELECT COUNT(*) FROM users WHERE age IS NULL",),
    ),
    Case(
        "streaming_british_age",
        "wording",
        "What is the average age of British users?",
        ("SELECT AVG(age) FROM users WHERE country = 'UK'",),
    ),
    Case(
        "streaming_peak_hour",
        "dates",
        "At what hour of the day do the most views start?",
        tuple(
            f"SELECT {hour} FROM views GROUP BY 1 ORDER BY COUNT(*) DESC LIMIT 1"
            for hour in (
                "strftime('%H', started_at)",
                "CAST(strftime('%H', started_at) AS INTEGER)",
                "strftime('%H:00', started_at)",
            )
        ),
    ),
    Case(
        "streaming_kids_nineties",
        "wording",
        "How many kids' titles were released in the nineties?",
        (
            "SELECT COUNT(*) FROM titles WHERE genre = 'Kids' "
            "AND release_year BETWEEN 1990 AND 1999",
        ),
    ),
    Case(
        "streaming_console",
        "no_match",
        "How many views came from a PlayStation?",
        ("SELECT COUNT(*) FROM views WHERE device = 'PlayStation'",),
    ),
    Case(
        "streaming_followup_percent",
        "followup",
        "in percent please",
        ("SELECT device, 100.0 * COUNT(*) / (SELECT COUNT(*) FROM views) FROM views GROUP BY 1",),
        history=(VIEWS_PER_DEVICE,),
    ),
    Case(
        "streaming_revenue",
        "refuse",
        "How much money did we make from premium subscriptions in 2025?",
    ),
]

# -------------------------------------------------------------------------------- logistics

LATE = "delivered > promised"
SHIPMENTS_PER_CARRIER = PastQuestion(
    "How many shipments did each carrier handle?",
    "SELECT carrier, COUNT(*) AS shipment_count FROM shipments GROUP BY carrier LIMIT 1000",
)

LOGISTICS = [
    Case(
        "logistics_lost",
        "wording",
        "How many packages got lost?",
        ("SELECT COUNT(*) FROM shipments WHERE status = 'LOST'",),
    ),
    Case(
        "logistics_on_the_way",
        "wording",
        "How many shipments are still on their way?",
        ("SELECT COUNT(*) FROM shipments WHERE status = 'IN_TRANSIT'",),
    ),
    Case(
        "logistics_late_share",
        "shares",
        "What percentage of delivered shipments arrived later than promised?",
        (f"SELECT 100.0 * SUM({LATE}) / COUNT(delivered) FROM shipments",),
    ),
    Case(
        "logistics_late_carrier",
        "shares",
        "Which carrier is late most often? Show the carrier and the percentage of its delivered "
        "shipments that came after the promised date.",
        (
            f"SELECT carrier, 100.0 * SUM({LATE}) / COUNT(delivered) FROM shipments GROUP BY 1 "
            "ORDER BY 2 DESC LIMIT 1",
        ),
    ),
    Case(
        "logistics_delivery_time",
        "dates",
        "Average delivery time in days for each service",
        (
            "SELECT service, AVG(julianday(delivered) - julianday(shipped)) FROM shipments "
            "GROUP BY 1",
        ),
    ),
    Case(
        "logistics_express_route",
        "wording",
        "How many express shipments went from Prague to Vienna?",
        (
            "SELECT COUNT(*) FROM shipments WHERE service = 'EXP' AND \"from\" = 'PRG' "
            "AND \"to\" = 'VIE'",
        ),
    ),
    Case(
        "logistics_damage_refunds",
        "wording",
        "How much have we refunded for damaged goods?",
        ("SELECT SUM(refund) FROM claims WHERE reason = 'damaged'",),
    ),
    Case(
        "logistics_undecided_claims",
        "wording",
        "How many claims have not been decided yet?",
        ("SELECT COUNT(*) FROM claims WHERE status = 'OPEN'",),
    ),
    Case(
        "logistics_insured",
        "wording",
        "How many shipments were insured?",
        ("SELECT COUNT(*) FROM shipments WHERE insured = 'TRUE'",),
    ),
    Case(
        "logistics_top_routes",
        "simple",
        "What are the 3 busiest routes? Show the origin, the destination and the number of "
        "shipments.",
        ('SELECT "from", "to", COUNT(*) FROM shipments GROUP BY 1, 2 ORDER BY 3 DESC LIMIT 3',),
        ordered=True,
    ),
    Case(
        "logistics_heavy_ups",
        "simple",
        "How many shipments heavier than 30 kg did UPS carry?",
        ("SELECT COUNT(*) FROM shipments WHERE carrier = 'UPS' AND weight_kg > 30",),
    ),
    Case(
        "logistics_claims_per_carrier",
        "multistep",
        "For each carrier, show the number of shipments and the number of claims.",
        (
            "SELECT s.carrier, COUNT(DISTINCT s.tracking_no), COUNT(c.claim_id) FROM shipments s "
            "LEFT JOIN claims c ON c.tracking_no = s.tracking_no GROUP BY 1",
        ),
    ),
    Case(
        "logistics_shipments_with_claims",
        "joins",
        "How many shipments have at least one claim?",
        ("SELECT COUNT(DISTINCT tracking_no) FROM claims",),
    ),
    Case(
        "logistics_returned_value",
        "wording",
        "What is the total price of the shipments from 2025 that were returned?",
        (
            "SELECT SUM(price) FROM shipments WHERE status = 'RETURNED_TO_SENDER' "
            "AND shipped LIKE '2025%'",
        ),
    ),
    Case(
        "logistics_longest_delay",
        "dates",
        "What is the longest delay, in days, between the promised and the actual delivery?",
        ("SELECT MAX(julianday(delivered) - julianday(promised)) FROM shipments",),
    ),
    Case(
        "logistics_quarter_revenue",
        "periods",
        "Total price of shipments sent in each month of the first quarter of 2025, in order",
        (
            "SELECT SUM(price) FROM shipments WHERE shipped BETWEEN '2025-01-01' AND "
            "'2025-03-31' GROUP BY strftime('%m', shipped) ORDER BY strftime('%m', shipped)",
        ),
        ordered=True,
    ),
    Case(
        "logistics_other_carrier",
        "no_match",
        "How many shipments did TNT deliver?",
        ("SELECT COUNT(*) FROM shipments WHERE carrier = 'TNT'",),
    ),
    Case(
        "logistics_followup_returned",
        "followup",
        "only those that came back to us",
        (
            "SELECT carrier, COUNT(*) FROM shipments WHERE status = 'RETURNED_TO_SENDER' "
            "GROUP BY 1",
        ),
        history=(SHIPMENTS_PER_CARRIER,),
    ),
    Case("logistics_driver", "refuse", "Which driver delivered the most packages?"),
]

# ------------------------------------------------------------------------------ real_estate

LISTINGS_PER_DISTRICT = PastQuestion(
    "How many listings are there per district?",
    "SELECT district, COUNT(*) AS listing_count FROM listings GROUP BY district LIMIT 1000",
)

REAL_ESTATE = [
    Case(
        "estate_flats_for_rent",
        "wording",
        "How many flats do we have for rent?",
        _either(
            "SELECT COUNT(*) FROM listings WHERE type = 'apartment' AND deal = 'rent' {and_}",
            "closed IS NULL",
        ),
    ),
    Case(
        "estate_price_per_meter",
        "wording",
        "What is the average price per square meter of houses for sale?",
        tuple(
            gold
            for measure in ("AVG(1.0 * price / area_m2)", "1.0 * SUM(price) / SUM(area_m2)")
            for gold in _either(
                f"SELECT {measure} FROM listings WHERE type = 'house' AND deal = 'sale' " "{and_}",
                "closed IS NULL",
            )
        ),
    ),
    Case(
        "estate_rent_by_district",
        "wording",
        "Average rent by district, most expensive first",
        _either(
            "SELECT district, AVG(price) FROM listings WHERE deal = 'rent' {and_} "
            "GROUP BY 1 ORDER BY 2 DESC",
            "closed IS NULL",
        ),
        ordered=True,
    ),
    Case(
        "estate_still_open",
        "nulls",
        "How many listings have not been closed yet?",
        ("SELECT COUNT(*) FROM listings WHERE closed IS NULL",),
    ),
    Case(
        "estate_days_to_sell",
        "dates",
        "How many days does it take on average to sell a house?",
        (
            "SELECT AVG(julianday(closed) - julianday(listed)) FROM listings "
            "WHERE type = 'house' AND deal = 'sale'",
        ),
    ),
    Case(
        "estate_best_agent",
        "nulls",
        "Which agent closed the most sales? Show the name and the number.",
        (
            "SELECT agent, COUNT(*) FROM listings WHERE deal = 'sale' AND closed IS NOT NULL "
            "GROUP BY 1 ORDER BY 2 DESC LIMIT 1",
        ),
    ),
    Case(
        "estate_family_flats",
        "wording",
        "How many apartments for sale with a balcony and at least 3 bedrooms are still available?",
        (
            "SELECT COUNT(*) FROM listings WHERE type = 'apartment' AND deal = 'sale' "
            "AND balcony = 'yes' AND bedrooms >= 3 AND closed IS NULL",
        ),
    ),
    Case(
        "estate_no_energy_class",
        "nulls",
        "For how many listings is the energy class missing?",
        ("SELECT COUNT(*) FROM listings WHERE energy_class IS NULL",),
    ),
    Case(
        "estate_offers_typo",
        "wording",
        "how many ofers did we get after viewings in march 2025",
        (
            "SELECT COUNT(*) FROM viewings WHERE outcome = 'offer made' "
            "AND viewed_at LIKE '2025-03%'",
        ),
    ),
    Case(
        "estate_viewings_average",
        "joins",
        "What is the average number of viewings per listing, counting listings nobody has viewed?",
        ("SELECT 1.0 * (SELECT COUNT(*) FROM viewings) / COUNT(*) FROM listings",),
    ),
    Case(
        "estate_popular_without_offer",
        "multistep",
        "How many listings had at least 5 viewings but never got an offer?",
        (
            "SELECT COUNT(*) FROM (SELECT listing_id FROM viewings GROUP BY listing_id "
            "HAVING COUNT(*) >= 5 AND SUM(outcome = 'offer made') = 0)",
        ),
    ),
    Case(
        "estate_interested_rate",
        "shares",
        "What percentage of viewings ended with the visitor not being interested?",
        ("SELECT 100.0 * SUM(outcome = 'not interested') / COUNT(*) FROM viewings",),
    ),
    Case(
        "estate_garage",
        "no_match",
        "How many garages are listed?",
        ("SELECT COUNT(*) FROM listings WHERE type = 'garage'",),
    ),
    Case(
        "estate_followup_houses",
        "followup",
        "what about houses only?",
        ("SELECT district, COUNT(*) FROM listings WHERE type = 'house' GROUP BY 1",),
        history=(LISTINGS_PER_DISTRICT,),
    ),
    Case("estate_parking", "refuse", "Which listings come with a parking space?"),
]

# ------------------------------------------------------------------------------------- bank

PAYMENTS_PER_ACCOUNT = PastQuestion(
    "How many payments did I make from each account?",
    "SELECT account, COUNT(*) AS payment_count FROM transactions WHERE amount < 0 "
    "GROUP BY account LIMIT 1000",
)

BANK = [
    Case(
        "bank_groceries",
        "wording",
        "How much did I spend on groceries in 2025?",
        _either_sign(
            "SUM(amount)",
            "FROM transactions WHERE category = 'Groceries' AND booked LIKE '2025%'",
        ),
    ),
    Case(
        "bank_biggest_expense",
        "wording",
        "What was my biggest single expense? Show the description and the amount.",
        (
            "SELECT description, amount FROM transactions ORDER BY amount LIMIT 1",
            "SELECT description, -amount FROM transactions ORDER BY amount LIMIT 1",
        ),
    ),
    Case(
        "bank_uncategorized",
        "nulls",
        "How many transactions don't have a category?",
        ("SELECT COUNT(*) FROM transactions WHERE category IS NULL",),
    ),
    Case(
        "bank_netflix",
        "wording",
        "How much have I paid Netflix in total?",
        _either_sign("SUM(amount)", "FROM transactions WHERE description = 'NETFLIX.COM'"),
    ),
    Case(
        "bank_uber",
        "wording",
        "How many times did I take an Uber?",
        ("SELECT COUNT(*) FROM transactions WHERE description = 'UBER *TRIP'",),
    ),
    Case(
        "bank_dining_share",
        "shares",
        "What percentage of my spending goes to restaurants?",
        (
            "SELECT 100.0 * SUM(CASE WHEN category = 'Dining' THEN amount ELSE 0 END) "
            "/ SUM(amount) FROM transactions WHERE amount < 0",
        ),
    ),
    Case(
        "bank_income",
        "simple",
        "What was my total income in 2024?",
        ("SELECT SUM(amount) FROM transactions WHERE amount > 0 AND booked LIKE '2024%'",),
    ),
    Case(
        "bank_credit_card",
        "wording",
        "How much did I spend with my credit card in 2025?",
        _either_sign(
            "SUM(amount)",
            "FROM transactions WHERE account = 'CREDIT' AND amount < 0 AND booked LIKE '2025%'",
        ),
    ),
    Case(
        "bank_what_is_left",
        "simple",
        "What is left after all income and spending?",
        ("SELECT SUM(amount) FROM transactions",),
    ),
    Case(
        "bank_average_health",
        "wording",
        "What is the average amount I pay for health-related things?",
        _either_sign("AVG(amount)", "FROM transactions WHERE category = 'Health'"),
    ),
    Case(
        "bank_most_expensive_month",
        "periods",
        "In which month of 2025 did I spend the most? Show the month and the amount.",
        tuple(
            f"SELECT {month}, {amount} FROM transactions WHERE amount < 0 "
            "AND booked LIKE '2025%' GROUP BY 1 ORDER BY SUM(amount) LIMIT 1"
            for month in (
                "strftime('%Y-%m', booked)",
                "strftime('%m', booked)",
                "CAST(strftime('%m', booked) AS INTEGER)",
            )
            for amount in ("SUM(amount)", "-SUM(amount)")
        ),
    ),
    Case(
        "bank_followup_starbucks",
        "followup",
        "only at Starbucks",
        (
            "SELECT account, COUNT(*) FROM transactions WHERE description = 'STARBUCKS 118' "
            "GROUP BY 1",
        ),
        history=(PAYMENTS_PER_ACCOUNT,),
    ),
    Case("bank_interest", "refuse", "What interest rate do I get on my savings account?"),
]

RANDOM_CASES: dict[str, list[Case]] = {
    "clinic": CLINIC,
    "company": COMPANY,
    "streaming": STREAMING,
    "logistics": LOGISTICS,
    "real_estate": REAL_ESTATE,
    "bank": BANK,
}
