"""Pure five-over cricket simulator. Over identifiers start at 1."""
from copy import deepcopy
from random import choice

TEAMS = ["Mumbai Tide", "Delhi Blaze"]
SQUADS = ["Ishan Arjun Kabir Dev Neel Aman Yash Rishi Ravi Shiv Manu".split(),
          "Rohan Aryan Kunal Ajay Harsh Jai Veer Raj Nikhil Adi Sahil".split()]
BUCKETS = ["0-5", "6-10", "11+"]
OUTCOMES = [0,0,0,1,1,1,1,2,2,3,4,4,6,"W","Wd","Nb"]


def start(game=1, first=None):
    return dict(game=game, innings=2 if first else 1, first=first,
                runs=0, wickets=0, legal=0, overs="0.0", rate=0,
                scores={}, strike=0, partner=1, current=[], done=False)


def market(s):
    if s["done"]:
        return dict(game=s["game"] + int(s["innings"] == 2), innings=3-s["innings"], over=1)
    over = s["legal"] // 6 + 1 + bool(s["current"])
    return dict(game=s["game"], innings=s["innings"], over=over) if over <= 5 else None


def points(pick, runs):
    actual = 0 if runs <= 5 else 1 if runs <= 10 else 2
    return [10, 3, 0][abs(BUCKETS.index(pick)-actual)]


def deliver(previous, seq, outcome=None):
    s = deepcopy(previous)
    if s["done"]:
        if s["innings"] == 1:
            s = start(s["game"], dict(runs=s["runs"], wickets=s["wickets"],
                                      scores=s["scores"], overs=s["overs"]))
        else:
            s = start(s["game"]+1)
    value = choice(OUTCOMES) if outcome is None else outcome
    legal = value not in ("Wd", "Nb")
    runs = int(value) if isinstance(value, int) else int(not legal)
    over = s["legal"] // 6 + 1
    batter = SQUADS[s["innings"]-1][s["strike"]]
    s["scores"][batter] = s["scores"].get(batter, 0) + (runs if legal else 0)
    s["runs"] += runs
    s["legal"] += int(legal)
    s["current"].append(value)
    if value == "W":
        s["wickets"] += 1
        s["strike"] = s["wickets"] + 1
    s["overs"] = f'{s["legal"]//6}.{s["legal"]%6}'
    s["rate"] = round(6*s["runs"]/s["legal"], 2) if s["legal"] else 0
    s["done"] = (s["legal"] == 30 or s["wickets"] == 10 or
                 bool(s["first"] and s["runs"] > s["first"]["runs"]))
    complete = legal and s["legal"] % 6 == 0
    if (legal and runs % 2 == 1) != complete:
        s["strike"], s["partner"] = s["partner"], s["strike"]
    recent = s["current"][:]
    total = sum(x if isinstance(x,int) else int(x!="W") for x in recent)
    if complete:
        s["current"] = []
    return dict(type="ball", matchId="demo", seq=seq, game=s["game"],
                innings=s["innings"], over=over, batter=batter, outcome=value,
                legal=legal, runs=runs, wicket=value=="W", recent=recent,
                overRuns=total, complete=complete, state=s, market=market(s))
