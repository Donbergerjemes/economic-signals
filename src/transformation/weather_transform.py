"""  
Weather Data Transformation
Author :
Data African
Description:
Transforms raw weather JSON data into clean ,tabular, CSV dataset.
Calculates risk features for logistics (corridor Mombasse -> Kampala)

"""
import json
from pathlib import Path
import pandas as pd

# loading all the raw data there we go 

def load_raw_data(file_path: Path)-> dict:
    """ Load raw JSON file from disk """
    if not file_path.exists():
        raise FileNotFoundError(f"Raw data file not found at : {file_path}")

    with open(file_path,"r",encoding="utf-8") as file:
        return json.load(file)

# Data transformation 
def transform_weather_data(raw_data:dict) -> pd.DataFrame:
    """ Transform raw open-meteo json into a structure dataframe with business feature"""

    hourly_data = raw_data.get("hourly",{})

     # converstion into pandas Dataframe

    df = pd.DataFrame(hourly_data)

    df["time"] = pd.to_datetime(df["time"])
    df["location"] = "Mombassa-Kampala Corridor"

    # implementing some feature to make it work 
    df["heavy_rain_risk"] = df["rain"] > 2.0
    df["high_wind_risk"]  = df["wind_speed_10m"] > 25.0

    # gloabal risk for transport

    df["transport_risk_level"] = "LOW"
    df.loc[df["heavy_rain_risk"] | df["high_wind_risk"],"transport_risk_level"] =  ("MODERATE")

    df.loc[
        df["heavy_rain_risk"]  & df["high_wind_risk"],"transport_risk_level"
    ] = "HIGH"

    return df

def save_processed_data(df: pd.DataFrame,output_path: Path) -> None:
    """ Save  processed Dataframe to csv """

    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)


def main():
    raw_file = Path("data/raw/weather.json")
    processed_file= Path("data/processed/weather_clean.csv")

    print("📖 Reading raw data from disk...")
    raw_data = load_raw_data(raw_file)

    print("⚙️ Transforming data and building business indicators...")
    clean_df = transform_weather_data(raw_data)

    print(f"📊 Dataset shape: {clean_df.shape[0]} rows, {clean_df.shape[1]} columns")

    print("💾 Saving processed dataset...")
    save_processed_data(clean_df, processed_file)

    print(f"✅ Clean dataset saved successfully at: {processed_file}")


if __name__ == "__main__":
    main()
