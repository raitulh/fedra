"""Recreate the X3 training recipe and held-out split. Optional, not used in tests."""
import json
from pathlib import Path

import numpy as np
import sklearn
from sklearn.datasets import load_digits
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPClassifier

X, y = load_digits(return_X_y=True)
train, test = train_test_split(
    np.arange(len(y)), test_size=0.2, random_state=42, stratify=y
)
x = (X[train] - 8.0) / 8.0
net = MLPClassifier(
    hidden_layer_sizes=(32,),
    activation="relu",
    solver="adam",
    batch_size=64,
    learning_rate_init=0.003,
    random_state=42,
    max_iter=250,
    tol=0.0001,
    n_iter_no_change=15,
)
net.fit(x, y[train])
w1, w2 = net.coefs_
b1, b2 = net.intercepts_
s1, s2 = [127 / np.max(np.abs(w)) for w in (w1, w2)]


def ints(v):
    return np.rint(v).astype(np.int64)


wi, bi = ints(w1 * s1), ints(b1 * s1 * 32)
h = np.maximum(0, ints(x * 32) @ wi + bi)
shift = int(np.ceil(np.log2(np.percentile(h, 99.9) / 127)))
wo, bo = ints(w2 * s2), ints(b2 * s2 * s1 * 32 / (1 << shift))
model = dict(
    w1=wi.tolist(),
    w2=wo.tolist(),
    b1=bi.tolist(),
    b2=bo.tolist(),
    shift=shift,
    sklearn=sklearn.__version__,
    numpy=np.__version__,
    samples=len(train),
    seed=42,
    iterations=int(net.n_iter_),
)
samples = [
    dict(index=int(i), label=int(y[i]), pixels=X[i].astype(int).tolist()) for i in test
]
for name, data in [
    ("mlp", model),
    ("heldout", samples),
    ("train_indices", train.tolist()),
]:
    Path("examples/" + name + ".json").write_text(json.dumps(data) + "\n")
print(
    "Recreated training recipe", sklearn.__version__, np.__version__, net.n_iter_, shift
)
