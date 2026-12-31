"""Who makes the next decoder pass when there are more objects than places (models/mesh_wrappers/turns.py): by hand on
small cases, one second a pass."""
from types import SimpleNamespace

from mesh_wrappers.turns import Turns


def _play(arrivals, passes, rows=2, turn=2, still_s=99.0, until=40):
    """arrivals: {pass: the objects that arrive just before it}; passes: how many each needs. Who made each pass, and who
    was still waiting to join before it."""
    turns, running, paused, queue, made, told, waited = Turns(turn, still_s), [], [], [], {}, [], []
    for now in range(1, until):
        queue += [SimpleNamespace(name=n) for n in arrivals.get(now, "")]
        while queue and turns.room(running, rows):
            if len(running) == rows:
                running.remove(last := turns.last(running))
                paused.append(last)
            running.append(queue.pop(0))
            turns.joins(running[-1], now)
        waited.append("".join(s.name for s in queue))
        chosen = turns.choose(running, paused, rows, now)
        assert len(chosen) == min(rows, len(running) + len(paused)) and len(set(map(id, chosen))) == len(chosen)
        everybody, running = running + paused, chosen
        paused = [s for s in everybody if s not in chosen]
        for s in running:
            made[s.name] = made.get(s.name, 0) + 1
            turns.passed(s, now)
        told.append("".join(sorted(s.name for s in running)))
        running = [s for s in running if made[s.name] < passes[s.name]]
        if not running and not paused and not queue and now >= max(arrivals):
            return told, waited
    raise AssertionError("never finished")


def test_with_a_place_for_everyone_nobody_ever_waits():
    told, waited = _play({1: "a", 3: "b"}, {"a": 4, "b": 3})
    assert told == ["a", "a", "ab", "ab", "b"] and not any(waited)


def test_a_new_object_goes_first_then_the_others_in_order_of_arrival():
    """c arrives when a and b have the two places: it makes its first turn (two passes) in b's, the last arrived, which
    then goes on; c again when a has finished."""
    told, waited = _play({1: "ab", 4: "c"}, {"a": 7, "b": 7, "c": 4})
    assert told == ["ab", "ab", "ab", "ac", "ac", "ab", "ab", "bc", "bc"] and not any(waited)


def test_new_objects_do_not_take_each_others_first_turn():
    """Five at once: two, two, one; the last ones wait for a place without having joined."""
    told, waited = _play({1: "abcde"}, dict.fromkeys("abcde", 2))
    assert told == ["ab", "ab", "cd", "cd", "e", "e"] and waited == ["cde", "cde", "e", "e", "", ""]


def test_one_place_goes_round_those_that_have_stood_still():
    """c and d have had their first turn: after three seconds still, two passes for c, then for d, then for b, whose place
    it was and who has stood still meanwhile; a, the first arrived, does not stop any more."""
    told, _ = _play({1: "ab", 2: "cd"}, dict.fromkeys("abcd", 20), still_s=3.0, until=80)
    assert told[:14] == ["ab", "ab", "cd", "cd", "ab", "ab", "ac", "ac", "ad", "ad", "ab", "ab", "ac", "ac"]
    assert all("a" in who for who in told[4:22])


def test_nobody_stands_still_for_much_longer_than_said():
    """Sixteen objects, eight places: from the first piece on, a mesh grows at least every still_s plus the turns before
    its own. Without the round the last ones stand still until the first ones have finished."""
    names = "abcdefghijklmnop"

    def longest(still_s):
        told, _ = _play({1: names}, dict.fromkeys(names, 200), rows=8, turn=5, still_s=still_s, until=900)
        gaps = []
        for n in names:
            at = [i for i, who in enumerate(told) if n in who]
            gaps.append(max(b - a for a, b in zip(at, at[1:])))
        return max(gaps)

    assert longest(20.0) <= 20 + 9 * 5 < longest(1e9)


def test_a_new_object_makes_more_passes_on_a_faster_gpu():
    """A quarter of a second, and five passes at least: on the GT 1030 a pass with eight objects takes 57 ms, on the RTX 3090
    10. The one that goes round has five on any GPU: the others that stand still wait behind it."""
    for rule, pass_s, first, again in ((Turns(), None, 5, 5), (Turns(), 0.057, 5, 5), (Turns(), 0.010, 25, 5), (Turns(), 0.028, 8, 5),
                                       (Turns(), 0.043, 5, 5), (Turns(), 4.0, 5, 5), (Turns(passes=3), 0.010, 3, 3)):  # so many, whatever the GPU
        new, still = SimpleNamespace(), SimpleNamespace(order=-1, turn=0, shown=-9.0)
        rule.pass_s = pass_s
        rule.joins(new, 0.0)
        assert new.turn == first
        new.turn = 0
        assert still in rule.choose([new], [still], 2, 0.0) and still.turn == again


def test_with_one_place_only_nobody_goes_round():
    """The round would take the only place there is: everyone would crawl."""
    told, _ = _play({1: "a", 2: "b"}, {"a": 9, "b": 9}, rows=1, still_s=2.0)
    assert told == ["a", "a", "b", "b"] + ["a"] * 7 + ["b"] * 7


def test_a_new_object_takes_the_place_that_goes_round_too():
    told, _ = _play({1: "ab", 3: "c", 8: "de"}, dict.fromkeys("abcde", 12), still_s=3.0, until=80)
    assert told[2:4] == ["ac", "ac"] and told[6] == "ac"  # c's turn comes round at the seventh pass...
    assert told[7:9] == ["de", "de"]  # ...stops for the two that have nothing yet...
    assert told[9] == "ac"            # ...and ends after them


def test_who_leaves_during_its_round_frees_it():
    """A client that goes away, or a mesh that ends: the round goes on with the others."""
    told, _ = _play({1: "ab", 2: "cd"}, {"a": 30, "b": 30, "c": 3, "d": 30}, still_s=3.0, until=99)
    assert told[6] == "ac" and told[7] == "ad"  # c needed only one pass more


def _going(name, order, turn=0, shown=0.0, helped=False):
    return SimpleNamespace(name=name, order=order, turn=turn, shown=shown, helped=helped)


def test_an_object_its_headset_is_making_goes_after_all_the_others():
    """Not even first come, nor in its first turn, nor the one that has stood still the longest."""
    a, b, c = _going("a", 0, helped=True), _going("b", 1), _going("c", 2)
    turns = Turns(2, still_s=3.0)
    assert turns.choose([a, b], [c], 2, now=1.0) == [b, c]
    assert turns.last([a, b]) is a and turns.room([_going("d", 3, turn=2, helped=True), b], 2) == 2
    a.shown, c.shown = 0.0, 5.0
    assert turns.choose([b, c], [a], 2, now=9.0) == [b, c] and a.turn == 0


def test_with_places_to_spare_the_edge_goes_on_with_it_too():
    a, b = _going("a", 0, helped=True), _going("b", 1)
    assert Turns(2).choose([b], [a], 2, now=1.0) == [b, a]


def test_a_headset_that_gives_up_leaves_the_object_where_it_was():
    a, b, c = _going("a", 0, helped=True), _going("b", 1), _going("c", 2)
    turns = Turns(2, still_s=99.0)
    turns.choose([b, c], [a], 2, now=1.0)
    a.helped = False
    assert turns.choose([b, c], [a], 2, now=2.0) == [a, b]
