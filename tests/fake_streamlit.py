"""A tiny stand-in for the streamlit module so app.py can be run headless in tests.

It replays scripted answers for each widget (by key or label) and records everything the
app would have displayed. It does not draw anything; it only checks that the UI code wires
the modules together correctly.
"""
import types


class _Box:
    """Stands in for columns, sidebar, and expanders: forwards calls to the fake module."""
    def __init__(self, st):
        self._st = st

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __getattr__(self, name):
        return getattr(self._st, name)


class UploadedFile:
    def __init__(self, name, data):
        self.name, self._data = name, data

    def getvalue(self):
        return self._data


def make(answers: dict, uploads: list, click_check: bool = True):
    st = types.ModuleType("streamlit")
    st.log = []
    st.session_state = {}

    def record(kind):
        def fn(*args, **kwargs):
            st.log.append((kind, args[0] if args else kwargs.get("body", "")))
        return fn

    for kind in ["title", "header", "subheader", "write", "caption", "markdown", "success", "warning",
                 "error", "info", "bar_chart", "dataframe", "image", "download_button", "set_page_config"]:
        setattr(st, kind, record(kind))
    st.cache_resource = lambda f: f
    st.rerun = lambda: None
    st.columns = lambda spec: [_Box(st) for _ in range(spec if isinstance(spec, int) else len(spec))]
    st.expander = lambda *a, **k: _Box(st)
    st.sidebar = _Box(st)
    st.file_uploader = lambda *a, **k: [UploadedFile(n, d) for n, d in uploads]
    st.multiselect = lambda label, options, format_func=None, key=None: answers.get(key, [])
    st.selectbox = lambda label, options, key=None: answers.get(key, options[0])
    st.radio = lambda label, options, horizontal=False, key=None: answers.get(key, options[0])
    st.button = lambda label, type=None: click_check and label == "Check my skin"
    return st
