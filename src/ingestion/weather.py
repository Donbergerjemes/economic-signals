""" 
weather Data collect 

Author :
Data African 

Description :
Download weather data from open-meteo API

for the Mombassa -> Kampala corridor.
"""

import requests
import json 
from pathlib import path


## getting the url to have the information about the data 

url = "https://api.open-meteo.com/v1/forecast?latitude=-1.286389&longitude=36.817223"

#initiazliing the parameters 
params = {
    "latitude": -1.286389,
    "longitude": 36.817223,
    "hourly":"temperature_2m,rain,wind_speed_10m,relative_humidity_2m"
}

response = requests.get(url,params=params)

print(response.url)
print(response.status_code)

# We can now format the data in a json format

data = response.json()

print(data)


def fetch_weather():
    pass

def validate_weather():
    pass

def save_weather():
    pass

def main():
    pass

if __name__ == "_main_":
    main()