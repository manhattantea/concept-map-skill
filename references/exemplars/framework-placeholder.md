## Where Placeholders Sit in Graph Execution

A **`tf.placeholder`** is an empty, typed entry socket inside a TensorFlow 1 static computation graph (`tf.Graph`) that lets callers supply concrete input arrays later when executing inside a `tf.Session`.

In TensorFlow 1, model construction and numerical execution happen in two separate phases. Put one concrete input array on paper before writing graph code:

```text
x_batch = [[1.5, -2.0, 0.5],
           [0.0,  4.0, 1.0]]   # 2 rows (samples) x 3 columns (features), float32
```

Every operation node inside `tf.Graph` expects a typed symbolic handle: a [[tensor]] carrying an element [[tensor-dtype]] (such as `tf.float32`) and a [[tensor-shape]] (such as `(2, 3)`). Baking `x_batch` directly into the graph as a constant locks the blueprint to those exact six numbers forever.

A placeholder solves that boundary by declaring the expected dtype and shape while storing zero numbers of its own. During graph build, `x = tf.placeholder(tf.float32, shape=(None, 3))` lets downstream matrix multiplications validate dimensions immediately. Concrete numbers exist only when `sess.run(...)` injects an array for `x`.

## Feeding Runtime Arrays Through a Session

Build a minimal TensorFlow 1 graph that takes batches of 3-feature vectors, multiplies them by a fixed weight vector `[2.0, -1.0, 0.5]`, and returns one linear score per row. Three concrete roadblocks trip up real TensorFlow 1 code along the way:

- **Missing feed dictionary:** Defining `x = tf.placeholder(tf.float32, shape=(2, 3))` and calling `sess.run(scores)` with no arguments aborts with `InvalidArgumentError: You must feed a value for placeholder tensor 'Placeholder'`. The runtime requires a [[feed-dict]] mapping `x` to concrete values (`feed_dict={x: x_batch}`).
- **Hardcoded batch size:** Evaluating a single live observation `[[1.5, -2.0, 0.5]]` of shape `(1, 3)` fails against `shape=(2, 3)` with a shape mismatch `ValueError`. Replacing the leading axis with `None` (the [[placeholder-batch-dimension]] convention `shape=(None, 3)`) accepts 1 row during inference or 64 rows during training.
- **Rank mismatch on single rows:** Passing a flat 1-D vector `[1.5, -2.0, 0.5]` of shape `(3,)` fails rank-2 validation `(None, 3)`. Reshape a single sample to `(1, 3)` before feeding it.

Combining all three fixes produces a clean runnable workflow:

```python
import numpy as np
import tensorflow.compat.v1 as tf

tf.disable_eager_execution()

graph = tf.Graph()
with graph.as_default():
    x = tf.placeholder(dtype=tf.float32, shape=(None, 3), name="obs_input")
    weights = tf.constant([[2.0], [-1.0], [0.5]], dtype=tf.float32)
    scores = tf.matmul(x, weights, name="linear_scores")

with tf.Session(graph=graph) as sess:
    batch_two = np.array([[1.5, -2.0, 0.5], [0.0, 4.0, 1.0]], dtype=np.float32)
    print(sess.run(scores, feed_dict={x: batch_two}))
    # Emits shape (2, 1): [[5.25], [-3.5]]  (1.5*2 + (-2)*(-1) + 0.5*0.5 = 5.25)

    single_row = np.array([[1.5, -2.0, 0.5]], dtype=np.float32)
    print(sess.run(scores, feed_dict={x: single_row}))
    # Emits shape (1, 1): [[5.25]] using the exact same compiled graph
```

Both `batch_two` (`[[5.25], [-3.5]]`) and `single_row` (`[[5.25]]`) execute without adding a single new node to `graph`.

## Shape Contracts and Stateful Alternatives

Every `tf.placeholder(dtype, shape=None, name=None)` enforces three invariants across graph construction and [[session-run]] execution:

1. **Fixed dtype, ephemeral lifetime:** The `dtype` is locked at node creation, while fed values live only for one `sess.run` call and vanish afterward. Concurrent threads can execute the same graph with separate `feed_dict` batches safely.
2. **Static versus dynamic shape split:** `x.shape` reports the compile-time shape `(None, 3)`, where unknown axes are `None`. When runtime math needs the live batch count $B$, use `tf.shape(x)[0]` to read the concrete integer (2 or 1) from the fed array.
3. **Subgraph-only demand:** A session requires feeds only for placeholders lying on the ancestor path of the fetched tensors. Fetching an inference tensor that depends only on `obs_input` succeeds without feeding training-only placeholders.

**Boundary trap (omitting `shape`):** Passing `shape=None` leaves rank completely unconstrained. Static shape inference downstream degrades to `<unknown>`, hiding dimension bugs until `sess.run` crashes later at runtime. Always specify known ranks and fixed feature dimensions (`(None, 3)`) whenever rank is fixed.

Choose between `tf.placeholder` and its sibling tensor sources based on data lifetime:

| Primitive | Where Data Lives | Mutability Across `sess.run` | Primary Use Case |
|---|---|---|---|
| `tf.placeholder` | Caller's Python/NumPy memory, copied per call | Ephemeral per `sess.run` via `feed_dict` | External minibatches, target labels, runtime flags |
| `tf.Variable` | Persistent in-session device/host buffer | Mutable state updated by `assign` or optimizers | Trainable weights, biases, global step counters |
| `tf.constant` | Embedded directly inside `GraphDef` | Immutable for the life of the graph | Fixed hyperparameters, static masks, small lookup tables |

## Wiring Placeholders Into Training and Evaluation

Treating a placeholder as an ephemeral per-call graph boundary covers both multi-input training steps and runtime mode switches cleanly.

**Multi-input RL rollout update:** In an A3C or PPO worker update in TensorFlow 1, one optimizer step pairs three arrays aligned along batch axis `(None,)`: an observation placeholder `obs_ph` of shape `(None, 84, 84, 4)` (`tf.float32`), a 1-D `tf.int32` [[action-placeholder]] `act_ph` of shape `(None,)`, and a `tf.float32` advantage placeholder `adv_ph` of shape `(None,)`. One `sess.run(train_op, feed_dict={obs_ph: obs_np, act_ph: act_np, adv_ph: adv_np})` call injects the whole rollout atomically without rebuilding graph ops.

**Zero-rebuild execution switches:** Defining `is_training = tf.placeholder(tf.bool, shape=(), name="is_training")` (or `tf.placeholder_with_default(False, shape=())`) lets dropout and batch normalization switch cleanly between training and evaluation inside one shared graph.

**Look-alike non-case (weights and high-throughput pipelines):** Never feed trainable model weights through a placeholder on every step; copying megabytes through `feed_dict` stalls GPU execution, so keep persistent parameters in `tf.Variable`. When disk-to-GPU input throughput dominates training time, replace Python `feed_dict` loops with native `tf.data.Dataset` iterators inside C++.

Every piece of `tf.placeholder` serves one contract: static dtype and shape checks validate graph wiring early, `None` batch axes allow variable batch sizes without rebuilding ops, and `feed_dict` keeps input arrays ephemeral per call. Without looking back, explain why `tf.shape(x)[0]` differs from `x.shape[0]`, fix a shape mismatch on a single sample `(3,)`, and state when `tf.Variable` replaces a placeholder.

## References

- Abadi, M., Barham, P., Chen, J., et al. (2016). *TensorFlow: A System for Large-Scale Machine Learning.* Proceedings of the 12th USENIX Symposium on Operating Systems Design and Implementation (OSDI '16), 265-283. https://www.usenix.org/conference/osdi16/technical-sessions/presentation/abadi
- TensorFlow API Documentation (`tf.compat.v1.placeholder`). *TensorFlow Core v2.x Compatibility Reference.* https://www.tensorflow.org/api_docs/python/tf/compat/v1/placeholder
- TensorFlow Guide. *Migrate from TensorFlow 1 to TensorFlow 2: Placeholders, Sessions, and Feed Dictionaries.* https://www.tensorflow.org/guide/migrate/migrate_tf2
