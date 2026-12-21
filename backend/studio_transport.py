def studio_url(path="", host="127.0.0.1", port=80):
    return f"http://{host}:{port}/{path.lstrip('/')}"
