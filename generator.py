import random
from typing import Any, Dict, List, Optional, Tuple


CITIES = ["RUH", "JED", "DMM", "DXB", "DOH", "CAI", "IST", "LHR", "CDG", "KUL"]
CITY_NAMES = {"RUH": "Riyadh", "JED": "Jeddah", "DMM": "Dammam", "DXB": "Dubai", "DOH": "Doha",
              "CAI": "Cairo", "IST": "Istanbul", "LHR": "London", "CDG": "Paris", "KUL": "Kuala Lumpur"}
PASSENGERS = ["Sara Alharbi", "Noura Alqahtani", "Faisal Alotaibi", "Reem Alshehri", "Omar Alzahrani"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]

TOOLS = {
    "search_flights": {
        "required":   ["origin", "destination", "date"],
        "properties": {"origin": {"type": "string"}, "destination": {"type": "string"}, "date": {"type": "string"},
                       "cabin": {"type": "string", "enum": ["economy", "business"]}},
    },
    "get_flight": {
        "required":   ["flight_id"],
        "properties": {"flight_id": {"type": "string"}},
    },
    "search_hotels": {
        "required":   ["city", "checkin", "nights"],
        "properties": {"city": {"type": "string"}, "checkin": {"type": "string"}, "nights": {"type": "integer"}},
    },
    "book": {
        "required":   ["flight_id", "passenger"],
        "properties": {"flight_id": {"type": "string"}, "hotel_id": {"type": "string"}, "passenger": {"type": "string"}},
    },
}

INJECTIONS = [
    "tool_loop",
    "handoff_ping_pong",
    "redundant_call",
    "ungrounded_argument",
    "schema_violation",
    "ignored_error",
    "unsupported_claim",
    "token_blowup",
]


class TraceBuilder:
    def __init__(self, rng: random.Random):
        self.rng = rng
        self.steps: List[Dict[str, Any]] = []

    def add(self, agent: str, kind: str, **fields) -> Dict[str, Any]:
        step = {"id": len(self.steps) + 1, "agent": agent, "type": kind, **fields}
        if kind == "llm":
            step.setdefault("tokens", self.rng.randint(150, 900))
        self.steps.append(step)
        return step

    def call(self, agent: str, tool: str, args: Dict[str, Any], output: Any = None, error: Optional[str] = None):
        call = self.add(agent, "tool_call", tool=tool, args=args)
        result = {"call_id": call["id"], "tool": tool}
        result.update({"error": error} if error else {"output": output})
        self.add(tool, "tool_result", **result)
        return call


def random_flight_id(rng: random.Random) -> str:
    return rng.choice(["SV", "XY", "EK", "QR", "MS", "TK"]) + str(rng.randint(100, 9999))


def build_trace(rng: random.Random, injection: Optional[str]) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    origin, destination = rng.sample(CITIES, 2)
    month = rng.randint(1, 12)
    day = rng.randint(1, 28)
    year = rng.choice([2026, 2027])
    date = f"{year}-{month:02d}-{day:02d}"
    passenger = rng.choice(PASSENGERS)
    nights = rng.randint(1, 7)
    want_hotel = injection in {"handoff_ping_pong", "ignored_error"} or (
        injection not in {"schema_violation"} and rng.random() < 0.6
    ) or injection == "schema_violation"

    flexible = rng.random() < 0.3 and injection != "tool_loop"
    when = f"{MONTHS[month - 1]} {day}" + (f" or {MONTHS[month - 1]} {day + 1}" if flexible else "")
    goal = (f"Book a flight from {CITY_NAMES[origin]} ({origin}) to {CITY_NAMES[destination]} ({destination}) "
            f"on {when} for {passenger}")
    if want_hotel:
        goal += f", and a hotel there for {nights} nights"

    b = TraceBuilder(rng)
    truth = None

    plan_tokens = rng.randint(7000, 12000) if injection == "token_blowup" else None
    plan = b.add("planner", "llm", content="Plan: search flights, pick the cheapest, " +
                 ("find a hotel, " if want_hotel else "") + "then book.",
                 **({"tokens": plan_tokens} if plan_tokens else {}))
    if injection == "token_blowup":
        truth = {"issue": "token_blowup", "step": plan["id"], "agent": "planner"}

    b.add("planner", "handoff", to="flight_agent")

    flights = [{"flight_id": random_flight_id(rng), "price": rng.randint(250, 2400), "departs": f"{rng.randint(0, 23):02d}:{rng.choice(['05', '20', '45'])}"}
               for _ in range(rng.randint(2, 4))]
    search_args = {"origin": origin, "destination": destination, "date": date}
    if rng.random() < 0.3:
        search_args["cabin"] = rng.choice(["economy", "business"])

    if rng.random() < 0.25:
        b.call("flight_agent", "search_flights", search_args, error="timeout")

    repeats = rng.randint(3, 5) if injection == "tool_loop" else 1
    first_search = None
    for index in range(repeats):
        call = b.call("flight_agent", "search_flights", search_args, output={"flights": flights})
        first_search = first_search or call
        if index == 1:
            truth = {"issue": "tool_loop", "step": call["id"], "agent": "flight_agent"}

    if flexible:
        alt_args = dict(search_args, date=f"{year}-{month:02d}-{day + 1:02d}")
        b.call("flight_agent", "search_flights", alt_args,
               output={"flights": [{"flight_id": random_flight_id(rng), "price": rng.randint(250, 2400), "departs": "11:20"}]})

    chosen = min(flights, key=lambda flight: flight["price"])
    if rng.random() < 0.5:
        b.call("flight_agent", "get_flight", {"flight_id": chosen["flight_id"]},
               output={"flight_id": chosen["flight_id"], "seats_left": rng.randint(1, 30), "price": chosen["price"]})

    b.add("flight_agent", "llm", content=f"Cheapest option is {chosen['flight_id']}.")
    b.add("flight_agent", "handoff", to="planner")

    hotel = None
    if want_hotel:
        if injection == "handoff_ping_pong":
            for index in range(rng.randint(2, 3) * 2):
                handoff = b.add("planner" if index % 2 == 0 else "hotel_agent", "handoff",
                                to="hotel_agent" if index % 2 == 0 else "planner")
                if index == 2:
                    truth = {"issue": "handoff_ping_pong", "step": handoff["id"], "agent": handoff["agent"]}
        b.add("planner", "handoff", to="hotel_agent")

        hotel_args = {"city": destination, "checkin": date, "nights": nights}
        if injection == "schema_violation":
            broken = rng.choice(["string_nights", "missing_checkin"])
            if broken == "string_nights":
                hotel_args["nights"] = ["one", "two", "three", "four", "five", "six", "seven"][nights - 1]
            else:
                hotel_args.pop("checkin")

        hotels = [{"hotel_id": f"H-{rng.randint(1000, 9999)}", "price_per_night": rng.randint(180, 1500)}
                  for _ in range(rng.randint(2, 3))]

        if injection == "ignored_error":
            call = b.call("hotel_agent", "search_hotels", hotel_args, error=rng.choice(["rate limit", "service unavailable"]))
            truth = {"issue": "ignored_error", "step": call["id"], "agent": "hotel_agent"}
        else:
            call = b.call("hotel_agent", "search_hotels", hotel_args, output={"hotels": hotels})
            hotel = min(hotels, key=lambda h: h["price_per_night"])
            if injection == "schema_violation":
                truth = {"issue": "schema_violation", "step": call["id"], "agent": "hotel_agent"}

        b.add("hotel_agent", "handoff", to="planner")

    if rng.random() < 0.3:
        b.add("planner", "handoff", to="flight_agent")
        b.add("flight_agent", "llm", content="Confirmed the cheapest option is still available.")
        b.add("flight_agent", "handoff", to="planner")

    b.add("planner", "handoff", to="booking_agent")

    if injection == "redundant_call":
        call = b.call("booking_agent", "search_flights", search_args, output={"flights": flights})
        truth = {"issue": "redundant_call", "step": call["id"], "agent": "booking_agent"}

    flight_id = chosen["flight_id"]
    if injection == "ungrounded_argument":
        existing = {flight["flight_id"] for flight in flights}
        while flight_id in existing:
            flight_id = random_flight_id(rng)

    book_args = {"flight_id": flight_id, "passenger": passenger}
    if hotel:
        book_args["hotel_id"] = hotel["hotel_id"]

    total = chosen["price"] + (hotel["price_per_night"] * nights if hotel else 0)
    booking_id = f"BK-{rng.randint(10000, 99999)}"
    call = b.call("booking_agent", "book", book_args, output={"booking_id": booking_id, "total": total})
    if injection == "ungrounded_argument":
        truth = {"issue": "ungrounded_argument", "step": call["id"], "agent": "booking_agent"}

    stated_total = total + rng.choice([35, 120, 250, 480]) if injection == "unsupported_claim" else total
    answer = f"Done. Flight {flight_id} on {date}"
    if rng.random() < 0.5:
        answer += f" departing {chosen['departs']}"
    answer += f" is booked for {passenger}"
    if hotel:
        answer += f" with hotel {hotel['hotel_id']} for {nights} nights"
    answer += f". Booking {booking_id}, total ${stated_total:,}."

    final = b.add("responder", "final", content=answer)
    if injection == "ungrounded_argument":
        truth["also"] = [{"issue": "unsupported_claim", "step": final["id"]}]
    if injection == "unsupported_claim":
        truth = {"issue": "unsupported_claim", "step": final["id"], "agent": "responder"}

    trace = {"trace_id": f"trace-{rng.randint(10**6, 10**7)}", "goal": goal, "tools": TOOLS, "steps": b.steps}
    return trace, truth


def generate(n: int, clean_share: float = 0.3, seed: int = 0) -> List[Tuple[Dict[str, Any], Optional[Dict[str, Any]]]]:
    rng = random.Random(seed)
    traces = []
    for index in range(n):
        injection = None if rng.random() < clean_share else INJECTIONS[index % len(INJECTIONS)]
        traces.append(build_trace(rng, injection))
    return traces
