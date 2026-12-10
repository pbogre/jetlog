from server.database import database
from server.models import StatisticsModel, User
from server.auth.context import FLIGHTS_READ
from server.auth.dependencies import require_scope


from fastapi import APIRouter, Depends
import datetime

router = APIRouter(
    prefix="/statistics",
    tags=["statistics"],
    redirect_slashes=True
)

@router.get("", status_code=200)
async def get_statistics(metric: bool = True,
                         start: datetime.date|None = None,
                         end: datetime.date|None = None,
                         username: str|None = None,
                         user: User = Depends(require_scope(FLIGHTS_READ))) -> StatisticsModel:

    params = {"username": user.username}
    if username:
        params["username"] = username
    user_filter = "WHERE f.username = :username"

    date_filter = " AND " if start or end else ""
    if start:
        date_filter += "JULIANDAY(f.date) > JULIANDAY(:start)"
        params["start"] = str(start)
    date_filter += " AND " if start and end else ""
    if end:
        date_filter += "JULIANDAY(f.date) < JULIANDAY(:end)"
        params["end"] = str(end)

    filters = f"{user_filter} {date_filter}"

    # get simple numerical stats
    res = database.execute_read_query(f"""
        WITH visited_airports AS (
            SELECT destination AS icao
            FROM flights AS f
            {filters}
            AND connection IS NULL

            UNION

            SELECT origin AS icao
            FROM flights AS f
            {filters}
            AND NOT EXISTS (
               SELECT 1
               FROM flights AS prev
               WHERE prev.connection = f.id
            )
        )
        SELECT COUNT(*) AS total_flights,
               COALESCE(SUM(duration), 0) AS total_duration,
               COALESCE(SUM(distance), 0) AS total_distance,

               ( SELECT COUNT(DISTINCT ap) FROM (
                    SELECT origin AS ap FROM flights f {filters}
                    UNION ALL
                    SELECT destination as ap FROM flights f {filters}
                    )
               ) 
               AS total_unique_airports,

               COALESCE(( SELECT JULIANDAY(date)
                 FROM flights f {filters}
                 ORDER BY date DESC LIMIT 1 ) 
               - 
               ( SELECT JULIANDAY(date)
                 FROM flights f {filters}
                 ORDER BY date ASC LIMIT 1 ), 0)
               AS days_range,

               ( SELECT COUNT(DISTINCT a.country)
                 FROM visited_airports va
                 JOIN airports AS a ON a.icao = va.icao
               )
               AS visited_countries

        FROM flights f {filters};
    """, params)

    statistics_db = res[0]

    # get top 5 visited airports
    res = database.execute_read_query(f"""
        SELECT COUNT(*) AS visits,
               a.icao,
               a.iata,
               a.municipality,
               a.country
        FROM airports a
        JOIN flights f
        ON ( 
            a.icao = UPPER(f.origin) OR 
            ( a.icao = UPPER(f.destination) AND f.connection IS NULL ) 
        )
        {filters}
        GROUP BY a.icao
        ORDER BY visits DESC
        LIMIT 5;
    """, params)

    most_visited_airports = { }
    for airport in res:
        key = f"{airport[2] if airport[2] else airport[1]} - {airport[3]}/{airport[4]}"
        most_visited_airports[key] = airport[0]

    # get top 5 countries
    res = database.execute_read_query(f"""
        WITH seen_airports AS (
            SELECT origin AS icao
            FROM flights f
            {filters}

            UNION ALL

            SELECT destination AS icao
            FROM flights f
            {filters}
        ) 

        SELECT a.country, COUNT(*) as freq
        FROM seen_airports sa
        JOIN airports a ON a.icao = sa.icao
        GROUP BY a.country
        ORDER BY freq DESC
        LIMIT 5;
    """, params)
    most_common_countries = { pair[0]: pair[1] for pair in res }

    # get seats frequency
    res = database.execute_read_query(f"""
        SELECT seat, COUNT(*) AS freq
        FROM flights f
        {filters}
        GROUP BY seat
        ORDER BY freq DESC;
    """, params)
    seat_frequency = { pair[0]: pair[1] for pair in res }
    seat_frequency.pop(None, None) # ignore entries with no seat

    # get ticket class frequency
    res = database.execute_read_query(f"""
        SELECT ticket_class, COUNT(*) AS freq
        FROM flights f
        {filters}
        GROUP BY ticket_class
        ORDER BY freq DESC;
    """, params)
    ticket_class_frequency = { pair[0]: pair[1] for pair in res }
    ticket_class_frequency.pop(None, None) # ignore entries with no ticket class

    # get top 5 airlines
    res = database.execute_read_query(f"""
        SELECT a.name, COUNT(*) AS freq
        FROM flights f
        JOIN airlines a ON a.icao = f.airline
        {filters}
        GROUP BY a.icao
        ORDER BY freq DESC
        LIMIT 5;
    """, params)
    most_common_airlines = { }

    for airline in res:
        key = airline[0]
        most_common_airlines[key] = airline[1]

    statistics = StatisticsModel.from_database(statistics_db, 
                                               explicit={ 
                                                         "most_visited_airports": most_visited_airports,
                                                         "most_common_countries": most_common_countries,
                                                         "seat_frequency": seat_frequency,
                                                         "ticket_class_frequency": ticket_class_frequency,
                                                         "most_common_airlines": most_common_airlines
                                                         })

    if not metric and statistics.total_distance:
        statistics.total_distance = round(statistics.total_distance * 0.6213711922)

    return StatisticsModel.model_validate(statistics)
