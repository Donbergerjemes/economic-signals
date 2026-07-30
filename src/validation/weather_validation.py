



def validate_weather(data):
     
    """
    Validate weather data returned by Open-Meteo API.
    Raises an exception if required fields are missing.
    """


    if not isinstance(data,dict):
        raise TypeError("Weather data must be a dictionary")


    #required top levels fields


    required_fields = [
        "latitude",
        "longitude",
        "hourly"
    ]


    for field in required_fields:
        if field not in data :
            raise ValueError(f"Missing required field: {field}")


    hourly = data["hourly"]


    if not isinstance(hourly,dict):
        raise TypeError(" 'hourly' must be a dictionary")


    # Required hourly variables


    required_hourly =[
       "time",
        "temperature_2m",
        "rain",
        "wind_speed_10m",
        "relative_humidity_2m"
    ]


    for variable in required_hourly:
        if variable not in hourly:
            raise ValueError(f"Missing hourly variable : {variable}")


    # check that all arrays have the same lenght


    expected_lenght = len(hourly["time"])


    for variable in required_hourly:
        if len(hourly[variable]) != expected_lenght:
            raise ValueError(
                f"Length mismatch in '{variable}'."
                f"Excepected {expected_lenght},got {len(hourly[variable])}"
            )
    print(" Weather data validation passed")


    return True

