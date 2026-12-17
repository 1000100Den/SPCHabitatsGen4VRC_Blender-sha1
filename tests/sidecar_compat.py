def as_v02(data):
    """Compare against the original v0.2 hashes, including all legacy fields."""
    assert data["schemaVersion"] == "0.3.0"
    legacy = data.copy()
    del legacy["habitat"]
    legacy["schemaVersion"] = "0.2.0"
    return legacy
