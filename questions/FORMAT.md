# How to write a question

```
@ kv-why | KV cache | 3 | servellm/cache.py::KVCache.update      short name | topic | how likely it's asked, 1 to 3 | the code
? What does the KV cache store?                                  the question
show: servellm/cache.py | torch.cat([self.k | 2                  optional: show this line and 2 around it, comments hidden
** It stores the keys and values. = key|keys / value|values      a key point (counts double) = ways to say it
 > What exactly is inside it?                                    asked when that point was missing
* It costs memory. = memory|ram / grow|grows|cost                a normal point
 > What does it cost?
x It stores the answer. = stores the answer|caches the output    a common wrong claim (minus 2)
 > Only keys and values.                                         why it's wrong
! It keeps the keys and values of ...                            a full answer, the way you'd say it
+ Why don't they change?                                         optional: one level deeper
* Because of the causal mask. = mask|causal
```

`a|b / c` means: a or b, and also c. Endings don't matter (`cache` finds `caching`).

The file starts with `folder:` (the project's folder) and `name:`. The code is `file::function` or `file::Class.method`.

Check it with `python tests/test_coach.py`: every full answer has to get full marks on its own sheet. Then `python cards.py --accept` remembers what the code looks like now.
