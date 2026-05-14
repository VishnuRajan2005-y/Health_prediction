import app


def test_validate_password_rules():
    assert app._validate_password("Short1") is not None
    assert app._validate_password("lowercase1") is not None
    assert app._validate_password("UPPERCASE1") is not None
    assert app._validate_password("NoNumber") is not None
    assert app._validate_password("GoodPass1") is None


def test_validate_predict_input_ok():
    form = {
        "age": "34",
        "bmi": "24.2",
        "bp": "118",
        "glucose": "95",
        "gender": "Male",
        "activity": "Moderate",
        "smoking": "Never",
        "alcohol": "Never",
    }
    assert app._validate_predict_input(form) is None


def test_validate_predict_input_bad_range():
    form = {
        "age": "190",
        "bmi": "24.2",
        "bp": "118",
        "glucose": "95",
        "gender": "Male",
        "activity": "Moderate",
        "smoking": "Never",
        "alcohol": "Never",
    }
    assert "Age" in app._validate_predict_input(form)


def test_explainability_returns_items():
    items = app._build_explainability(58, 31, 145, 160, "Low", "Current", "Regular")
    assert isinstance(items, list)
    assert len(items) >= 1


def test_disclaimer_present():
    assert "not a diagnosis" in app.MEDICAL_DISCLAIMER.lower()
