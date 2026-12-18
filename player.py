"""Adaptive heads-up no-limit Hold'em bounty bot."""
import random
from engine import Bot, Fold, Check, Call, Raise, estimate_equity

class Player(Bot):
    def on_match_start(self, info):
        self.rng = random.Random(9103)
        self.opp = {"hands": 0, "raises": 0, "calls": 0, "folds": 0}

    def on_hand_start(self, state):
        pass

    def _equity(self, s):
        n = {"preflop": 240, "flop": 320, "turn": 280, "river": 120}.get(s.street, 220)
        return estimate_equity(s.hole_cards, s.board, iters=n)

    def _strength(self, s, e):
        # Bounty has extra value: at showdown it pays when it belongs to the
        # best five; before that, a hit on the board is already known.
        p = 1.0 if s.bounty_hit else (0.30 if any(c[0] == s.my_bounty for c in s.hole_cards) else 0.0)
        return min(.995, e + min(.075, .035 * p + (.018 if s.bounty_hit else 0)))

    def _opp_adjust(self):
        h = max(1, self.opp["hands"])
        return max(-.10, min(.10, .05 * (self.opp["raises"] / max(1, self.opp["calls"] + 1) - .7) + .10 * (self.opp["folds"] / h - .25)))

    def _raise(self, s, strength, facing):
        if Raise not in s.legal_actions:
            return None
        if s.max_raise < s.min_raise:
            return None
        if facing:
            amount = max(s.min_raise, int(s.opp_bet * (2.25 if strength > .78 else 2.0)))
        else:
            amount = max(s.min_raise, int(s.pot * (.62 if strength > .82 else .43 if strength > .62 else .30)))
        amount = min(s.max_raise, amount)
        return amount if amount >= s.min_raise else None

    def get_action(self, s):
        e = self._equity(s)
        strength = self._strength(s, e)
        facing = s.cost_to_call > 0
        odds = s.cost_to_call / max(1, s.pot + s.cost_to_call)
        position = .025 if s.is_button else -.015
        adjust = self._opp_adjust()
        if facing:
            threshold = odds + .035 - position - adjust + (.015 if s.street == "river" else 0)
            raise_amt = self._raise(s, strength, True)
            if raise_amt is not None and strength > max(.72, threshold + .16):
                return Raise(raise_amt)
            if strength >= threshold:
                return Call()
            if raise_amt is not None and strength > threshold - .06 and self.rng.random() < .10 + max(0, adjust):
                return Raise(raise_amt)
            return Fold()
        raise_amt = self._raise(s, strength, False)
        fold_rate = self.opp["folds"] / max(1, self.opp["hands"])
        bluff = s.street != "river" and not s.bounty_hit and s.is_button and fold_rate > .18
        cutoff = .66 if s.is_button else .72
        if raise_amt is not None and (strength >= cutoff or (bluff and strength > .38 and self.rng.random() < .18)):
            return Raise(raise_amt)
        return Check() if Check in s.legal_actions else Fold()

    def on_hand_end(self, result):
        self.opp["hands"] += 1
        for street, who, action, amount in result.history:
            if who != "opp":
                continue
            if action == "raise": self.opp["raises"] += 1
            elif action == "call": self.opp["calls"] += 1
            elif action == "fold": self.opp["folds"] += 1
