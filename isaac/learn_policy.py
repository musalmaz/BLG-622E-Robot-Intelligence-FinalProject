"""Success predictors and policy of the learned edge-pinch skill L (isaac/skill_learn.py; training: tools/train_learn.py).

Q(o, a) = P(success | observation o, parameters a), a small CNN on the height map (3 x G x G) + an MLP on the scalars and a.
Two predictors: pinch Q_g(o1, a_g) (label: episode success) and push Q_p(o0, a_p) (label: push_ok x max_a Q_g(o1, a), the value of the
state the push leaves: a two-step Q backup).

Selection (v2). l0 picked argmax_a Q by CEM over [0,1]^n and failed 0/100 on held-out objects: the search found corners of the action
space with 2 training samples where the net extrapolated to Q > 0.9 (offline model-based optimisation exploiting model error). Now:
an ensemble of K nets trained on bootstrap resamples, candidates drawn from the behaviour (data-collection) distribution, and the
score is the lower confidence bound mean - LCB_K * std over the ensemble."""
import numpy as np
import torch
import torch.nn as nn

N_SCAL = 8
LCB_K = 1.0
N_CAND = 1024
# exploration mixture of isaac/collect_learn.py (the behaviour distribution): 40 % uniform, 30 % around C, 30 % around push_rim
PRIOR_P = {"C": [0.25, 0.5, 0.1, 0.5, 0.625, 0.333], "push_rim": [0.75, 0.5, 0.5, 0.29, 0.25, 1.0]}
PRIOR_G = {"C": [0.5, 0.45, 0.2, 0.375], "push_rim": [0.5, 0.6, 0.0, 0.375]}


def explore(rng, prior, n):
    """One decision of the exploration mixture."""
    u = rng.random()
    if u < 0.4:
        return rng.random(n)
    mu = np.array(prior["C" if u < 0.7 else "push_rim"])
    return np.clip(mu + rng.normal(0, 0.15, n), 0, 1)


def behaviour(rng, prior, n_act, n):
    """n samples of the exploration mixture, vectorised."""
    u = rng.random(n)
    mu = np.where((u < 0.7)[:, None], np.array(prior["C"])[None], np.array(prior["push_rim"])[None])
    A = np.clip(mu + rng.normal(0, 0.15, (n, n_act)), 0, 1)
    uni = u < 0.4
    A[uni] = rng.random((int(uni.sum()), n_act))
    return A
SCAL_SCALE = np.array([10, 10, 100, 100, 10, 10, 1, 10], np.float32)     # m -> dm / cm; valid fraction


def prep(maps, scal):
    """maps (..., 3, G, G): occupancy, height (m), valid -> height in cm; scal (..., 8) scaled."""
    m = np.array(maps, np.float32, copy=True)
    m[..., 1, :, :] *= 100.0
    return m, np.asarray(scal, np.float32) * SCAL_SCALE


class QNet(nn.Module):
    """v2. v1 (action concatenated onto a 256-d CNN code) fitted the action almost linearly: its partial dependence on pinch pitch
    rose 0.51 -> 0.84 while the data's success is 0.01 at low pitch and ~0.75 from pitch 0.3 on; the observation path overfitted
    first and early stopping ended training before the action was learned. Now each action dimension is RBF-encoded (N_RBF
    centres) through its own MLP, and the observation code is narrowed to 64 with dropout."""
    N_RBF = 10

    def __init__(self, n_act, G=32, width=128, drop=0.3):
        super().__init__()
        self.cnn = nn.Sequential(nn.Conv2d(3, 16, 3, 2, 1), nn.ReLU(), nn.Conv2d(16, 32, 3, 2, 1), nn.ReLU(),
                                 nn.Conv2d(32, 64, 3, 2, 1), nn.ReLU(), nn.Conv2d(64, 64, 3, 2, 1), nn.ReLU(), nn.Flatten(),
                                 nn.Dropout(drop), nn.Linear(64 * (G // 16) ** 2, 64), nn.ReLU())
        self.register_buffer("centres", torch.linspace(0, 1, self.N_RBF))
        self.act = nn.Sequential(nn.Linear(n_act * self.N_RBF, 64), nn.ReLU(), nn.Linear(64, 64), nn.ReLU())
        self.mlp = nn.Sequential(nn.Linear(64 + N_SCAL + 64, width), nn.ReLU(), nn.Linear(width, width), nn.ReLU(),
                                 nn.Linear(width, 1))

    def embed(self, maps):
        return self.cnn(maps)

    def head(self, emb, scal, act):
        w = 1.0 / (self.N_RBF - 1)
        rbf = torch.exp(-0.5 * ((act[..., None] - self.centres) / w) ** 2).flatten(-2)
        return self.mlp(torch.cat([emb, scal, self.act(rbf)], -1)).squeeze(-1)

    def forward(self, maps, scal, act):
        return self.head(self.embed(maps), scal, act)


def load(path, device="cpu"):
    """-> (push nets, pinch nets, checkpoint); a net list per head (ensemble; v1 checkpoints hold one net)."""
    ck = torch.load(path, map_location=device, weights_only=False)
    heads = []
    for k in ("push", "pinch"):
        states = ck[k]["states"] if "states" in ck[k] else [ck[k]["state"]]
        nets = []
        for st in states:
            net = QNet(ck[k]["n_act"])
            net.load_state_dict(st)
            nets.append(net.eval().to(device))
        heads.append(nets)
    return heads[0], heads[1], ck


@torch.no_grad()
def scores(nets, maps, scal, A, k=LCB_K):
    """Ensemble Q for one observation and candidate actions A (n, n_act) -> (lcb, mean, std)."""
    dev = next(nets[0].parameters()).device
    m, s = prep(maps, scal)
    mt = torch.from_numpy(m)[None].to(dev)
    st = torch.from_numpy(s)[None].to(dev).expand(len(A), -1)
    at = torch.from_numpy(np.asarray(A, np.float32)).to(dev)
    Q = np.stack([torch.sigmoid(n.head(n.embed(mt).expand(len(A), -1), st, at)).cpu().numpy() for n in nets])
    mu, sd = Q.mean(0), (Q.std(0) if len(nets) > 1 else np.zeros(len(A)))
    return mu - k * sd, mu, sd


def select(nets, maps, scal, prior, n_act, rng, n=N_CAND, k=LCB_K):
    """argmax of the LCB over n candidates from the behaviour distribution -> (a, lcb, mean, std)."""
    A = behaviour(rng, prior, n_act, n)
    lcb, mu, sd = scores(nets, maps, scal, A, k)
    i = int(np.argmax(lcb))
    return A[i], float(lcb[i]), float(mu[i]), float(sd[i])


class Policy:
    """For isaac/collect_learn.py and the evaluation: push(obs0) and pinch(obs1) -> parameters in [0,1]^n."""

    def __init__(self, path, source="sgbm", k=LCB_K):
        self.qp, self.qg, self.ck = load(path)
        self.source, self.k = source, k
        self.last = {}

    def push(self, obs, rng):
        f = obs[self.source]
        a, l, m, s = select(self.qp, f["maps"], f["scal"], PRIOR_P, self.ck["push"]["n_act"], rng, k=self.k)
        self.last.update(q_push=m, sd_push=s, lcb_push=l)
        return a

    def pinch(self, obs, rng):
        f = obs[self.source]
        a, l, m, s = select(self.qg, f["maps"], f["scal"], PRIOR_G, self.ck["pinch"]["n_act"], rng, k=self.k)
        self.last.update(q_pinch=m, sd_pinch=s, lcb_pinch=l)
        return a


# ------------------------------------------------------------------------------------------------ table force, per push round
# The robot_table_force stops of press-drag depend on the state of the push round, not on the first observation: a force head on
# (o0, a_p) ranked the stops of model-chosen presses with AUC 0.54-0.59, one on the round state with 0.83. After a round that moved
# the object backwards a press stops in 14.8 % of rounds, a back push in 0 of 862. So the push parameters are re-chosen every round:
#   argmax_a  LCB Q_p(o0, a) - lam * P(table-force stop | round state, a)
N_ROUND = 14
ROUND_SCALE = np.array([3, 20, 10, 25, 40, 8, 50, 50, 1, 1, 1, 1, 1, 1], np.float32)


def round_feats(k, over, over_prev, scal0, A):
    """Round state and candidate parameters A (n, 6) -> (n, N_ROUND). over, over_prev (None in round 0): measured overhang (mm)
    at this round and the one before; scal0: scalars of the first observation (m)."""
    A = np.atleast_2d(np.asarray(A, np.float32))
    n, hy = len(A), 500.0 * scal0[5]
    need = 10.0 + 30.0 * A[:, 5] - over
    d_edge = 1000.0 * scal0[0] - (over - 1000.0 * scal0[7]) - (A[:, 2] - 0.5) * 1.4 * hy         # press point to the table edge
    st = np.stack([np.full(n, k), np.full(n, over), np.full(n, 0.0 if over_prev is None else over - over_prev), need, d_edge,
                   np.full(n, 1000.0 * scal0[2]), np.full(n, 500.0 * scal0[4]), np.full(n, hy)], 1)
    return (np.concatenate([st, A], 1) / ROUND_SCALE).astype(np.float32)


def risk_net():
    return nn.Sequential(nn.Linear(N_ROUND, 64), nn.ReLU(), nn.Dropout(0.2), nn.Linear(64, 64), nn.ReLU(), nn.Linear(64, 1))


class ForceAware:
    """Per-round push selection. The candidate set is drawn once per episode, so the choice changes only when the risk does."""

    def __init__(self, policy, path, lam=1.0):
        self.p, self.lam = policy, lam
        self.nets = []
        for st in torch.load(path, map_location="cpu", weights_only=False)["states"]:
            n = risk_net()
            n.load_state_dict(st)
            self.nets.append(n.eval())

    @torch.no_grad()
    def risk(self, X):
        x = torch.from_numpy(X)
        return np.mean([torch.sigmoid(n(x)[:, 0]).numpy() for n in self.nets], 0)

    def start(self, obs, rng):
        f = obs[self.p.source]
        self.scal0 = f["scal"]
        self.A = behaviour(rng, PRIOR_P, self.p.ck["push"]["n_act"], N_CAND)            # same draws as Policy.push
        self.lcb, self.mu, self.sd = scores(self.p.qp, f["maps"], f["scal"], self.A, self.p.k)
        return self.choose(0, 1000.0 * f["over"], None)

    def choose(self, k, over, over_prev, obs=None):
        r = self.risk(round_feats(k, over, over_prev, self.scal0, self.A))
        done = over >= 10.0 + 30.0 * self.A[:, 5] - 4.0                                 # goal already met: no push, no force
        i = int(np.argmax(self.lcb - self.lam * np.where(done, 0.0, r)))
        self.p.last.update(q_push=float(self.mu[i]), sd_push=float(self.sd[i]), lcb_push=float(self.lcb[i]))
        self.p.last.setdefault("risk", []).append(round(float(r[i]), 4))
        return self.A[i]


class RoundQ:
    """Per-round re-choice by Q_r(round state, a) = P(episode success) (tools/train_round.py). Round 0 is Policy.push unchanged. Later the
    parameters change only if the ensemble's lower bound of the gain over the current ones is positive:
      argmax_a  mean(d) - k * std(d),  d_i = Q_i(s, a) - Q_i(s, a_now)."""

    def __init__(self, policy, path, k=1.0):
        self.p, self.k, self.nets = policy, k, []
        for st in torch.load(path, map_location="cpu", weights_only=False)["states"]:
            n = risk_net()
            n.load_state_dict(st)
            self.nets.append(n.eval())

    def start(self, obs, rng):
        self.scal0, self.a = obs[self.p.source]["scal"], self.p.push(obs, rng)
        self.A = behaviour(np.random.default_rng(0), PRIOR_P, len(self.a), N_CAND)      # own stream: pinch draws stay paired
        return self.a

    @torch.no_grad()
    def choose(self, k, over, over_prev, obs=None):
        x = torch.from_numpy(round_feats(k, over, over_prev, self.scal0, np.concatenate([self.a[None], self.A])))
        Q = np.stack([torch.sigmoid(n(x)[:, 0]).numpy() for n in self.nets])
        d = Q[:, 1:] - Q[:, :1]
        g = d.mean(0) - self.k * d.std(0)
        i = int(np.argmax(g))
        self.p.last.setdefault("gain", []).append(round(float(g[i]), 4))
        if g[i] > 0:
            self.a = self.A[i]
        return self.a
