"""Thin ETABS COM connection used by every script (ETABS 22, ETABSv1 API)."""
import subprocess

import comtypes.client

PROG_ID = "CSI.ETABS.API.ETABSObject"
KN_M_C = 6


def etabs_pid(title="Tower21"):
    """Process id of the ETABS window whose title contains `title` (other ETABS sessions are left alone)."""
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          f"(Get-Process ETABS -ErrorAction SilentlyContinue | Where-Object {{ $_.MainWindowTitle -match '{title}' }}).Id"],
                         capture_output=True, text=True).stdout.split()
    if len(out) != 1:
        raise RuntimeError(f"expected one ETABS window with '{title}' in its title, found {len(out)}")
    return int(out[0])


def connect(start=False, title="Tower21"):
    """Start a new ETABS (start=True) or attach to the one showing `title`. Returns (etabs_object, SapModel)."""
    helper = comtypes.client.CreateObject("ETABSv1.Helper")
    import comtypes.gen.ETABSv1 as E
    helper = helper.QueryInterface(E.cHelper)
    if start:
        obj = helper.CreateObjectProgID(PROG_ID)
        ok(obj.ApplicationStart(), "ApplicationStart (license?)")
    else:
        obj = helper.GetObjectProcess(PROG_ID, etabs_pid(title))
    return obj, obj.SapModel


def table(m, key, cases=None, combos=None, group="All"):
    """Any ETABS display table as a pandas DataFrame (numbers converted where possible)."""
    import pandas as pd
    m.DatabaseTables.SetLoadCasesSelectedForDisplay(cases or [])
    m.DatabaseTables.SetLoadCombinationsSelectedForDisplay(combos or [])
    r = m.DatabaseTables.GetTableForDisplayArray(key, [""], group, 0, [], 0, [])
    fields, n, data = list(r[2]), r[3], list(r[4])
    if r[-1] != 0:
        raise RuntimeError(f"table {key} failed (ret={r[-1]})")
    df = pd.DataFrame([data[i * len(fields):(i + 1) * len(fields)] for i in range(n)], columns=fields)
    for c in df.columns:
        try:
            df[c] = pd.to_numeric(df[c])
        except (ValueError, TypeError):
            pass
    return df


def ok(ret, what):
    """ETABS returns 0 on success; anything else is a failure we must not ignore."""
    code = ret[-1] if isinstance(ret, (list, tuple)) else ret
    if code != 0:
        raise RuntimeError(f"{what} failed (ret={code})")
    return ret


def nl_output(m, mode=2):
    """Nonlinear static / staged case results in the display tables: 1 envelope, 2 step-by-step, 3 last step."""
    r = list(m.DatabaseTables.GetOutputOptionsForDisplay(False, 0, 0, 0, False, 0, 0, False, 0, 0, 0, 0, 0, 0, 0))
    r[11] = mode
    ok(m.DatabaseTables.SetOutputOptionsForDisplay(*r[:15]), "output options")
