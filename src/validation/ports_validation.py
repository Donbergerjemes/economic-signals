"""
Ports Data validation 

Author:
Data African
"""

def validate_ports(data: dict) ->None:
    """ validate that the ports data playload is structure correctly"""

    if not isinstance(data,dict):
        raise TypeError("Ports data must be a dictionary")

    # we check the presence of key field

    required_key= ["port_id","port_name","metrics","vessels"]

    for key in required_key:
        if key not in data:
            raise ValueError(f"Missing required field in ports playload: '{key}'")
        
    print("✅ Ports data schema validation passed!")