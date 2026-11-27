"""The app's real work: readers, rules and calculations. Never imports Qt.

Split by job so Claude can change one part safely and a slow part can later be
replaced by a Rust version without touching the rest:
    readers  turn files into data (parse only, decide nothing)
    rules    decide pass / warn / fail from app/rules.yaml (the domain expert's knowledge)
    calc     maths, if the app has any
Start small: a tiny app can keep everything in its command file. Split into core/
once a command passes about 300 lines, or as soon as it has rules.
"""
