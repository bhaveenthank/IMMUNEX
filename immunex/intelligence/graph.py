"""Temporal inventory knowledge graph (NetworkX MultiDiGraph).

Nodes: SKU, BIN, REC (sku@bin record), EV (warehouse events), ORD (orders), OBS (counts),
INC (incidents), HYP (hypotheses). Every event node keeps event_time and ingest_time so a query
"as of time t" only walks over what was known at t.

Edges carry a relation name, e.g. MOVED_FROM / MOVED_TO for transfers. A MOVED_TO edge keeps the
transfer status on it - it is NOT proof the stock arrived.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import networkx as nx

from immunex import types as T


def rec_node(rec):
    return f"REC:{rec[0]}@{rec[1]}"


@dataclass
class Retrieval:
    anchor: tuple
    t: float
    events: list = field(default_factory=list)       # Event objects reached
    records: set = field(default_factory=set)        # same-SKU records reached
    hops: dict = field(default_factory=dict)         # node -> hop distance
    nodes: set = field(default_factory=set)


class TemporalGraph:
    def __init__(self, bins: dict, adjacency: dict):
        self.G = nx.MultiDiGraph()
        self.adjacency = adjacency
        self._start_index = {}
        for b, info in bins.items():
            self.G.add_node(f"BIN:{b}", type="bin", bin=b, zone=info.zone)
        for b, nbs in adjacency.items():
            for n in nbs:
                self.G.add_edge(f"BIN:{b}", f"BIN:{n}", rel="ADJACENT_TO")

    # -- building ---------------------------------------------------------------------------------
    def _ensure_rec(self, rec):
        n = rec_node(rec)
        if n not in self.G:
            self.G.add_node(n, type="record", sku=rec[0], bin=rec[1])
            sn = f"SKU:{rec[0]}"
            if sn not in self.G:
                self.G.add_node(sn, type="sku", sku=rec[0])
            self.G.add_edge(sn, n, rel="HAS_RECORD")
            self.G.add_edge(n, f"BIN:{rec[1]}", rel="STORED_AT")
        return n

    def add_event(self, e: T.Event):
        k = e.kind
        if k == T.FEED_GAP:
            return
        if k == T.ORDER_CREATED:
            on = f"ORD:{e.ref}"
            self.G.add_node(on, type="order", order=e.ref, t=e.event_time, ingest=e.ingest_time, sku=e.sku, event=e)
            self.G.add_edge(on, self._ensure_rec((e.sku, e.bin)), rel="AFFECTS_ORDER")
            return
        en = f"EV:{e.event_id}"
        self.G.add_node(en, type="event", kind=k, event=e, t=e.event_time, ingest=e.ingest_time, sku=e.sku)
        if k == T.TRANSFER_START:
            self._start_index[e.ref] = en
            self.G.add_edge(en, self._ensure_rec((e.sku, e.src)), rel="MOVED_FROM", status="STARTED")
            if e.dst:
                self.G.add_edge(en, self._ensure_rec((e.sku, e.dst)), rel="MOVED_TO", status="UNCONFIRMED")
        elif k == T.TRANSFER_CONFIRM:
            if e.ref in self._start_index:
                self.G.add_edge(en, self._start_index[e.ref], rel="CONFIRMS")
            for rec in e.records():
                self.G.add_edge(en, self._ensure_rec(rec), rel="CONFIRMED_AT")
        elif k == T.PICK:
            self.G.add_edge(en, self._ensure_rec((e.sku, e.bin)), rel="PICKED_FROM", status=e.status)
        elif k in (T.RECEIPT, T.RETURN):
            self.G.add_edge(en, self._ensure_rec((e.sku, e.bin)), rel="RECEIVED_AT", ref=e.ref)
        elif k == T.SCAN:
            self.G.add_edge(en, self._ensure_rec((e.sku, e.bin)), rel="OBSERVED_AT")

    def add_observation(self, obs: T.Observation):
        on = f"OBS:{obs.obs_id}"
        self.G.add_node(on, type="observation", t=obs.time, ingest=obs.time, observed=obs.observed, recorded=obs.recorded)
        self.G.add_edge(on, self._ensure_rec(obs.rec), rel="VERIFIED_BY")

    def add_incident(self, inc):
        n = f"INC:{inc.incident_id}"
        self.G.add_node(n, type="incident", t=inc.opened_at, ingest=inc.opened_at)
        self.G.add_edge(n, self._ensure_rec(inc.anchor), rel="CONCERNS")

    def add_hypothesis(self, h, t):
        n = f"HYP:{h.hyp_id}"
        self.G.add_node(n, type="hypothesis", kind=h.kind, t=t, ingest=t)
        self.G.add_edge(f"INC:{h.incident_id}", n, rel="HAS_HYPOTHESIS")
        for eid in h.support_ids:
            if f"EV:{eid}" in self.G:
                self.G.add_edge(f"EV:{eid}", n, rel="SUPPORTS")
        for eid in h.contradict_ids:
            if f"EV:{eid}" in self.G:
                self.G.add_edge(f"EV:{eid}", n, rel="CONTRADICTS")
        for c in h.checks:
            kind, target = T.parse_check_id(c)
            if kind == "COUNT":
                self.G.add_edge(n, self._ensure_rec(target), rel="REQUIRES_CHECK")

    # -- retrieval ------------------------------------------------------------------------------
    def retrieve(self, anchor, t: float, lookback_min: float, max_hops: int = 4) -> Retrieval:
        """Bounded BFS around an anchor record, as of time t.

        rules: events must be ingested by t and have happened inside the lookback window,
        record nodes must be the same SKU, bins only the anchor bin and its neighbours.
        """
        sku, abin = anchor
        start = rec_node(anchor)
        out = Retrieval(anchor=anchor, t=t)
        if start not in self.G:
            return out
        allowed_bins = {f"BIN:{abin}"} | {f"BIN:{b}" for b in self.adjacency.get(abin, [])}
        G = self.G
        seen = {start: 0}
        q = deque([start])
        while q:
            n = q.popleft()
            h = seen[n]
            if h >= max_hops:
                continue
            for m in list(G.successors(n)) + list(G.predecessors(n)):
                if m in seen:
                    continue
                d = G.nodes[m]
                typ = d.get("type")
                if typ in ("event", "order"):
                    if d["ingest"] > t or d["t"] < t - lookback_min or d["t"] > t:
                        continue
                elif typ == "record":
                    if d["sku"] != sku:
                        continue
                elif typ == "sku":
                    if d["sku"] != sku:
                        continue
                elif typ == "bin":
                    if m not in allowed_bins:
                        continue
                else:
                    continue    # obs / incidents / hypotheses are not evidence for retrieval
                seen[m] = h + 1
                q.append(m)
        out.hops = seen
        out.nodes = set(seen)
        for n in seen:
            d = G.nodes[n]
            if d.get("type") == "event":
                out.events.append(d["event"])
            elif d.get("type") == "record":
                out.records.add((d["sku"], d["bin"]))
        out.events.sort(key=lambda e: e.event_time)
        return out

    def subgraph_for(self, nodes):
        return self.G.subgraph(nodes).copy()
