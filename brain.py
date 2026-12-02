from flask import Flask, request, jsonify

print("******** THIS IS MY SERVER FILE ********")

import sqlite3
import threading
import pickle
import pandas as pd
from datetime import datetime
import os
import random
import json
import time
from collections import deque


# ==========================================================
# FLASK APP
# ==========================================================

app = Flask(__name__)


# ==========================================================
# LOAD AI MODEL
# ==========================================================

print("Loading AI model...")

with open("effigence_model.pkl", "rb") as f:
    bundle = pickle.load(f)

MODEL = bundle["model"]
FEATURES = bundle["features"]
MODEL_NAME = bundle["model_name"]

print(f"Model Loaded : {MODEL_NAME}")
print(f"Features : {FEATURES}")


# ==========================================================
# SQLITE DATABASE
# ==========================================================

# A hosted demo generates readings; pointing EFFIGENCE_DB at another file
# keeps that synthetic data out of the real sensor database.
DB_FILE = os.environ.get("EFFIGENCE_DB", "database.db")

DB = sqlite3.connect(
    DB_FILE,
    check_same_thread=False
)

CURSOR = DB.cursor()

DB_LOCK = threading.Lock()


# ==========================================================
# CREATE TABLES
# ==========================================================

CURSOR.execute("""
CREATE TABLE IF NOT EXISTS room_sensor(

id INTEGER PRIMARY KEY AUTOINCREMENT,

timestamp TEXT,

temperature REAL,

humidity REAL,

light INTEGER,

motion INTEGER

)
""")


CURSOR.execute("""
CREATE TABLE IF NOT EXISTS smart_socket(

id INTEGER PRIMARY KEY AUTOINCREMENT,

timestamp TEXT,

current REAL,

power REAL,

relay TEXT

)
""")


CURSOR.execute("""
CREATE TABLE IF NOT EXISTS predictions(

id INTEGER PRIMARY KEY AUTOINCREMENT,

timestamp TEXT,

predicted_kwh REAL,

decision TEXT

)
""")


DB.commit()

print("Database Ready")


# ==========================================================
# REINFORCEMENT LEARNING ENGINE (Q-LEARNING)
# ==========================================================

class ReinforcementLearningEngine:
    def __init__(self):
        self.alpha = 0.1      # Learning Rate
        self.gamma = 0.9      # Discount Factor
        self.epsilon = 0.05   # Exploration Rate (5% chance to explore)
        self.q_file = "rl_q_table.pkl"
        
        # Load existing Q-Table if it exists to maintain memory across reboots
        if os.path.exists(self.q_file):
            try:
                with open(self.q_file, "rb") as f:
                    data = pickle.load(f)
                    self.q_switch = data.get("q_switch", {})
                    self.q_socket = data.get("q_socket", {})
            except Exception as e:
                print("Error loading Q-Table, initializing new tables:", e)
                self.q_switch = {}
                self.q_socket = {}
        else:
            self.q_switch = {}
            self.q_socket = {}
            
    def get_state(self, motion, light):
        # Discretize light into bins of 500 to keep the state space manageable
        light_bin = min(int(light) // 500, 8)
        return (int(motion), light_bin)
        
    def get_action(self, q_table, state, explore=True):
        # Initialize state in Q-table if it has never been seen
        if state not in q_table:
            q_table[state] = [0.0, 0.0] # [Action 0: OFF, Action 1: ON]
            
        # Epsilon-Greedy Strategy
        if explore and random.uniform(0, 1) < self.epsilon:
            return random.choice([0, 1]) # Explore
            
        # Exploit best known action
        return 0 if q_table[state][0] >= q_table[state][1] else 1
        
    def update_q(self, q_table, state, action, reward):
        if state not in q_table:
            q_table[state] = [0.0, 0.0]
            
        # Q-Learning Formula (Contextual Bandit approach for stateless environment)
        predict = q_table[state][action]
        max_q = max(q_table[state][0], q_table[state][1])
        target = reward + self.gamma * max_q
        
        q_table[state][action] += self.alpha * (target - predict)
        
    def save(self):
        with DB_LOCK:
            with open(self.q_file, "wb") as f:
                pickle.dump({
                    "q_switch": self.q_switch,
                    "q_socket": self.q_socket
                }, f)

# Instantiate Global RL Agent
RL_AGENT = ReinforcementLearningEngine()
print("Reinforcement Learning Engine Ready")


# ==========================================================
# SHARED MEMORY
# ==========================================================

# ---------------- ROOM SENSOR ----------------

room_data = {

    "temperature": 25,

    "humidity": 50,

    "light": 1500,

    "motion": 0

}


# ---------------- SMART SOCKET ----------------

socket_data = {

    "current": 0,

    "power": 0,

    "relay": "OFF"

}


# ---------------- SMART SWITCH ----------------

switch_data = {

    "switch": "OFF",

    "reason": "Initial State"

}


# ---------------- AI ----------------

latest_prediction = {

    "kwh": 0,

    "decision": "OFF"

}


# ==========================================================
# SETTINGS
# ==========================================================

SUPPLY_VOLTAGE = 230.0


# ==========================================================
# SMART SWITCH LIGHT THRESHOLD
# ==========================================================

LIGHT_ON_THRESHOLD = 1500          # default; overridden by comfort_config.json


# ==========================================================
# COMFORT CONFIG  (written by the dashboard, read live here)
# ==========================================================

COMFORT_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "comfort_config.json"
)

_comfort_cache = {"mtime": 0, "data": {}}


def comfort_config():
    """Comfort settings the dashboard can change, re-read when the file changes.

    Keeps the dashboard's Comfort screen honest: editing the light threshold
    there actually changes what the smart switch does, rather than only
    changing a number on a web page. Falls back to the defaults above if the
    file is missing or unreadable.
    """
    try:
        m = os.path.getmtime(COMFORT_FILE)
        if m != _comfort_cache["mtime"]:
            with open(COMFORT_FILE) as f:
                _comfort_cache["data"] = json.load(f)
            _comfort_cache["mtime"] = m
    except Exception:
        pass
    return _comfort_cache["data"]


def light_threshold():
    try:
        v = int(comfort_config().get("light_on_threshold", LIGHT_ON_THRESHOLD))
        return max(0, min(v, 4095))
    except (TypeError, ValueError):
        return LIGHT_ON_THRESHOLD


print("Server Ready")


# ==========================================================
# DATABASE HELPER FUNCTIONS
# ==========================================================

def save_room_data():

    with DB_LOCK:

        CURSOR.execute("""

        INSERT INTO room_sensor(

        timestamp,

        temperature,

        humidity,

        light,

        motion

        )

        VALUES(?,?,?,?,?)

        """,

        (

        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),

        room_data["temperature"],

        room_data["humidity"],

        room_data["light"],

        int(room_data["motion"])

        )

        )

        DB.commit()


def save_socket_data():

    with DB_LOCK:

        CURSOR.execute("""

        INSERT INTO smart_socket(

        timestamp,

        current,

        power,

        relay

        )

        VALUES(?,?,?,?)

        """,

        (

        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),

        socket_data["current"],

        socket_data["power"],

        socket_data["relay"]

        )

        )

        DB.commit()


def save_prediction():

    with DB_LOCK:

        CURSOR.execute("""

        INSERT INTO predictions(

        timestamp,

        predicted_kwh,

        decision

        )

        VALUES(?,?,?)

        """,

        (

        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),

        latest_prediction["kwh"],

        latest_prediction["decision"]

        )

        )

        DB.commit()


# ==========================================================
# PRINT COMPLETE STATUS
# ==========================================================

def print_status():

    print("\n===============================")

    print("ROOM SENSOR")

    print(f"Temperature : {room_data['temperature']} °C")

    print(f"Humidity    : {room_data['humidity']} %")

    print(f"Light       : {room_data['light']}")

    print(f"Motion      : {room_data['motion']}")


    print("\nSMART SOCKET")

    print(f"Current     : {socket_data['current']} A")

    print(f"Power       : {socket_data['power']} W")

    print(f"Relay       : {socket_data['relay']}")


    print("\nSMART SWITCH")

    print(f"Switch      : {switch_data['switch']}")

    print(f"Reason      : {switch_data['reason']}")

    print(f"Threshold   : {light_threshold()}")


    print("\nAI")

    print(f"Prediction  : {latest_prediction['kwh']:.3f} kWh")

    print(f"Decision    : {latest_prediction['decision']}")

    print("===============================\n")


# ==========================================================
# FEATURE ENGINEERING
# ==========================================================

def calculate_power():

    socket_data["power"] = round(

        socket_data["current"] * SUPPLY_VOLTAGE,

        2

    )

    return socket_data["power"]


# ----------------------------------------------------------
# Live readings -> the daily scale the model was trained on
# ----------------------------------------------------------

HOME_BASE_KWH_DAY = 8.0     # assumed rest-of-home use per day, until a whole-home meter is installed
WINDOW_S = 30 * 60          # average over the last 30 minutes
power_history = deque()
motion_history = deque()


def _push(hist, value):

    now = time.time()

    hist.append((now, value))

    while hist and now - hist[0][0] > WINDOW_S:
        hist.popleft()


def _mean(hist, default=0.0):

    return sum(v for _, v in hist) / len(hist) if hist else default


def calculate_base_load():

    calculate_power()

    _push(power_history, socket_data["power"])

    socket_kwh_day = _mean(power_history) / 1000.0 * 24      # socket watts -> kWh per day

    return round(HOME_BASE_KWH_DAY + socket_kwh_day, 3)


def calculate_hdd():

    temp = room_data["temperature"]

    return max(

        0.0,

        18.0 - temp

    )


def calculate_cdd():

    temp = room_data["temperature"]

    return max(

        0.0,

        temp - 24.0

    )


def calculate_daylight_loss():

    LDR_MAX = 4095

    light = max(0, min(room_data["light"], LDR_MAX))

    return round((LDR_MAX - light) / LDR_MAX * 2.27, 3)        # rescaled to the training range 0-2.27


def calculate_supply_factor():

    return 1.0


def calculate_occupancy():

    _push(motion_history, int(room_data["motion"]))

    return round(_mean(motion_history), 3)                      # share of the last 30 min with motion


# ==========================================================
# BUILD AI FEATURE VECTOR
# ==========================================================

def build_features():

    feature_dict = {

        "base_load_kwh": calculate_base_load(),

        "hdd": calculate_hdd(),

        "cdd": calculate_cdd(),

        "daylight_loss": calculate_daylight_loss(),

        "supply_factor": calculate_supply_factor(),

        "occupancy": calculate_occupancy()

    }

    return pd.DataFrame(

        [feature_dict]

    )[FEATURES]


# ==========================================================
# AI PREDICTION
# ==========================================================

def predict_energy():

    global latest_prediction

    try:

        X = build_features()

        prediction = MODEL.predict(X)[0]

        prediction = round(

            float(prediction),

            3

        )

        latest_prediction["kwh"] = prediction

        return prediction


    except Exception as e:

        print("\nAI Prediction Error")

        print(e)

        latest_prediction["kwh"] = 0.0

        return 0.0


# ==========================================================
# SMART SOCKET DECISION ENGINE (RL INTEGRATED)
# ==========================================================

HIGH_POWER_THRESHOLD = 1000

HIGH_PREDICTION_THRESHOLD = 0.50

NO_MOTION_TIMEOUT_S = 15 * 60   # keep the socket ON until no motion for 15 minutes
ROOM_STALE_S = 120               # no room reading for 2 minutes -> keep socket ON (fail-safe)

last_motion_time = time.time()   # grace period after the server starts
last_room_time = None


def decide_relay():

    global latest_prediction
    global socket_data

    prediction = latest_prediction["kwh"]
    power = socket_data["power"]
    motion = room_data["motion"]
    temperature = room_data["temperature"]
    humidity = room_data["humidity"]
    light = room_data["light"]

    print("\nSMART SOCKET DEBUG:")
    print("motion =", motion)
    print("power =", power)
    print("temperature =", temperature)

    # ------------------------------------------------------
    # REINFORCEMENT LEARNING AGENT DECISION
    # ------------------------------------------------------
    
    now = time.time()
    room_fresh = last_room_time is not None and now - last_room_time < ROOM_STALE_S
    recently_occupied = now - last_motion_time < NO_MOTION_TIMEOUT_S
    occupied = recently_occupied or not room_fresh

    state = RL_AGENT.get_state(occupied, light)
    q = RL_AGENT.q_socket.get(state)
    if q is None or q[0] == q[1]:
        action_idx = 1 if occupied else 0     # unseen situation: follow occupancy, don't cut power blindly
    else:
        action_idx = RL_AGENT.get_action(RL_AGENT.q_socket, state, explore=False)  # no random power cuts

    decision = "ON" if action_idx == 1 else "OFF"

    # ------------------------------------------------------
    # REWARD EVALUATION (Based on strict user rules)
    # ------------------------------------------------------
    
    if not room_fresh:
        target_decision = "ON"
        reason = "No room data - kept ON (fail-safe)"
    elif motion:
        target_decision = "ON"
        reason = "Occupied (RL Policy)"
    elif recently_occupied:
        target_decision = "ON"
        mins_left = (NO_MOTION_TIMEOUT_S - (now - last_motion_time)) / 60
        reason = f"Recently occupied - OFF in {mins_left:.0f} min if still empty"
    else:
        target_decision = "OFF"
        reason = "No occupancy for 15 min (RL Policy)"

    # Assign Reward
    if decision == target_decision:
        reward = 10
    else:
        reward = -10

    # Update Q-Table and Save
    RL_AGENT.update_q(RL_AGENT.q_socket, state, action_idx, reward)
    RL_AGENT.save()

    # Apply Decision
    socket_data["relay"] = decision
    latest_prediction["decision"] = reason

    print("Socket RL State   =", state)
    print("Socket RL Reward  =", reward)
    print("Socket Decision   =", decision)
    print("Socket Reason     =", reason)

    return decision


# ==========================================================
# SMART SWITCH DECISION ENGINE (RL INTEGRATED)
# ==========================================================

def decide_smart_switch():

    global switch_data

    light = room_data["light"]
    motion = room_data["motion"]

    print("\nSMART SWITCH DEBUG:")
    print("LDR Value =", light)
    print("Motion    =", motion)
    print("Threshold =", light_threshold())

    # ------------------------------------------------------
    # REINFORCEMENT LEARNING AGENT DECISION
    # ------------------------------------------------------
    
    state = RL_AGENT.get_state(motion, light)
    action_idx = RL_AGENT.get_action(RL_AGENT.q_switch, state)
    
    decision = "ON" if action_idx == 1 else "OFF"

    # ------------------------------------------------------
    # REWARD EVALUATION (Based on strict user rules)
    # ------------------------------------------------------
    
    if not motion:
        target_decision = "OFF"
        reason = "No Occupancy (RL Policy)"
        
    elif motion and light >= light_threshold():
        target_decision = "OFF"
        reason = "Sufficient Light (RL Policy)"
        
    elif motion and light < light_threshold():
        target_decision = "ON"
        reason = "Occupied and Low Light (RL Policy)"

    # Assign Reward
    if decision == target_decision:
        reward = 10
    else:
        reward = -10

    # Update Q-Table and Save
    RL_AGENT.update_q(RL_AGENT.q_switch, state, action_idx, reward)
    RL_AGENT.save()

    # Apply Decision
    switch_data["switch"] = decision
    switch_data["reason"] = reason

    print("Switch RL State   =", state)
    print("Switch RL Reward  =", reward)
    print("Switch Decision   =", switch_data["switch"])
    print("Switch Reason     =", switch_data["reason"])

    return switch_data["switch"]


# ==========================================================
# COMPLETE AI PIPELINE
# ==========================================================

def process_ai():

    prediction = predict_energy()

    relay = decide_relay()

    save_prediction()

    print_status()

    print("Feature Vector")

    print(build_features())

    print()

    print(

        f"Predicted Energy : "

        f"{prediction:.3f} kWh"

    )

    print(

        f"Socket Relay Decision : "

        f"{relay}"

    )

    print()

    return relay


# ==========================================================
# ROOM SENSOR ENDPOINT
# ==========================================================

@app.route("/reading", methods=["POST"])

def receive_room_data():

    print(

        ">>> /reading endpoint called",

        flush=True

    )

    global room_data


    try:

        data = request.get_json()


        if data is None:

            return jsonify({

                "status": "error",

                "message": "No JSON received"

            }), 400


        room_data["temperature"] = float(

            data.get(

                "temperature",

                room_data["temperature"]

            )

        )


        room_data["humidity"] = float(

            data.get(

                "humidity",

                room_data["humidity"]

            )

        )


        room_data["light"] = int(

            data.get(

                "light",

                room_data["light"]

            )

        )


        room_data["motion"] = bool(

            data.get(

                "motion",

                room_data["motion"]

            )

        )

        # Remember when the room last reported, and when it last saw motion
        global last_room_time, last_motion_time

        last_room_time = time.time()

        if room_data["motion"]:
            last_motion_time = last_room_time


        # Save latest room data

        save_room_data()


        # Existing Smart Socket / AI processing

        process_ai()


        # Calculate Smart Switch command using RL Agent

        decide_smart_switch()


        print_status()


        return jsonify({

            "status": "success",

            "prediction_kwh":
                latest_prediction["kwh"],

            # Existing Smart Socket command
            "relay":
                socket_data["relay"],

            "decision":
                latest_prediction["decision"],

            # Smart Switch information
            "smart_switch":
                switch_data["switch"],

            "switch_reason":
                switch_data["reason"]

        })


    except Exception as e:

        print("Room Endpoint Error")

        print(e)


        return jsonify({

            "status": "error",

            "message": str(e)

        }), 500


# ==========================================================
# SMART SOCKET UPDATE
# ==========================================================

@app.route(

    "/socket/update",

    methods=["POST"]

)

def socket_update():

    print(

        ">>> /socket/update endpoint called",

        flush=True

    )


    global socket_data


    try:

        data = request.get_json()


        if data is None:

            return jsonify({

                "status": "error",

                "message": "No JSON"

            }), 400


        socket_data["current"] = float(

            data.get(

                "current",

                socket_data["current"]

            )

        )


        # Calculate estimated power

        socket_data["power"] = round(

            socket_data["current"]

            * SUPPLY_VOLTAGE,

            2

        )


        if "relay" in data:

            socket_data["relay"] = data["relay"]


        save_socket_data()


        # Existing AI processing

        process_ai()


        return jsonify({

            "status": "success",

            "power":
                socket_data["power"],

            "prediction":
                latest_prediction["kwh"]

        })


    except Exception as e:

        print("Socket Endpoint Error")

        print(e)


        return jsonify({

            "status": "error",

            "message": str(e)

        }), 500


# ==========================================================
# SMART SOCKET REQUESTS RELAY COMMAND
# ==========================================================

@app.route(

    "/socket/command",

    methods=["GET"]

)

def socket_command():

    return jsonify({

        "relay":
            socket_data["relay"],

        "prediction":
            latest_prediction["kwh"],

        "decision":
            latest_prediction["decision"]

    })


# ==========================================================
# SMART SWITCH REQUESTS COMMAND
# ==========================================================

@app.route(

    "/switch/command",

    methods=["GET"]

)

def switch_command():

    return jsonify({

        "switch":
            switch_data["switch"],

        "light":
            room_data["light"],

        "motion":
            room_data["motion"],

        "threshold":
            light_threshold(),

        "reason":
            switch_data["reason"]

    })


# ==========================================================
# HEALTH CHECK
# ==========================================================

@app.route(

    "/health",

    methods=["GET"]

)

def health():

    return jsonify({

        "server": "running",

        "model":
            MODEL_NAME,

        "prediction":
            latest_prediction["kwh"],

        # Smart Socket
        "socket_relay":
            socket_data["relay"],

        # Smart Switch
        "smart_switch":
            switch_data["switch"],

        "light":
            room_data["light"],

        "motion":
            room_data["motion"]

    })


# ==========================================================
# HOME
# ==========================================================

@app.route("/")

def home():

    return """

    <h2>Effigence AI Server</h2>

    <p>Status : Running</p>

    <p>Model : {}</p>

    """.format(MODEL_NAME)


# ==========================================================
# MAIN
# ==========================================================

if __name__ == "__main__":

    print()

    print(

        "========================================="

    )

    print(

        "Effigence AI Server Started"

    )

    print(

        "Listening on Port 5000"

    )

    print(

        "========================================="

    )


    app.run(

        host="0.0.0.0",

        port=5000,

        debug=False,

        threaded=True

    )