
# Utility to test exporters without running GUI
from modules.exporters import export_waypoints_json, export_gcode
draw=[((0,0),(10,0),"Layer1"), ((10,0),(10,10),"Layer1")]
move=[((10,10),(0,10),"Layer1")]
export_waypoints_json("waypoints.json", draw, move)
export_gcode("paths.gcode", draw, move)
print("Exported waypoints.json and paths.gcode")
