"""Rebuild the whole ETABS model from scratch: geometry -> elements (s02) -> loads/cases/combos (s03).
Usage: uv run python make_model.py [q]  (writes nothing to stdout pipes: redirect to a log file)"""
import s02_build_model
import s03_loads
from etabs import connect, ok

s02_build_model.main()
obj, m = connect()
obj.Hide()  # s03 adds ~4600 facade point loads: keep the window hidden while it works
try:
    s03_loads.main(m)  # pass the model: a hidden window has no title to attach by
finally:
    obj.Unhide()
