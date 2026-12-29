# Contributing

- A new risk needs three things: a check in `shield/judge.py`, a safe version in `shield/reference.py`, and one question in the skill.
- A new example needs an honest flow and a test that fails on the safe version and works on the unsafe one (`examples/tasks.py`).
- Python standard library only. No real keys, addresses, customer data or live systems.
- Run `cd examples && python3 check.py` and `cd shield && python3 judge.py < reference.py && python3 test_judge.py` before a pull request.
