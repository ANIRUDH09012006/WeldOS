"""robot/ — motion control ONLY. No weld code here.

Exports the robot side of WeldOS:
  UR12e               — robot facts (reach, payload, joints)
  TrajectoryPoint / generate_trajectory — seam -> robot path
  SimulatedRobotDriver — fake robot for Part 1 (no hardware)
"""
from robot.driver import RobotDriver, SimulatedRobotDriver
from robot.kinematics import can_reach, check_edge_reachable
from robot.trajectory import TrajectoryPoint, generate_trajectory
from robot.ur12e import UR12e

__all__ = ["UR12e", "TrajectoryPoint", "generate_trajectory",
           "RobotDriver", "SimulatedRobotDriver",
           "can_reach", "check_edge_reachable"]
