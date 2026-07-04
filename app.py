from flask import Flask, render_template, jsonify, request, Response, send_from_directory
from flask_cors import CORS
import os
import mysql.connector
import atexit
import time
import paho.mqtt.client as mqtt
import json
import threading
from datetime import datetime
import pytz
from queue import Queue
from ultralytics import YOLO
import cv2
from collections import deque

latency_buffer = deque(maxlen=10)

db_queue = Queue(maxsize=100)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DIST_DIR = os.path.join(
    BASE_DIR,
    'iot-dashboard',
    'dist'
)

LOG_DIR = os.path.join(
    BASE_DIR,
    "log_images"
)

os.makedirs(
    LOG_DIR,
    exist_ok=True
)

app = Flask(__name__)
CORS(app)

current_command = {
    "feed": False,
    "lamp": False,
    "auto" : False,
    "fan": False
}

latest_setpoint = {
    "suhu": 0,
    "hum": 0,
    "gas": 0,
    "water": 0,
    "last_update": 0
}

detection_status = "NORMAL"
detected_class_global = "-"
latest_status = {}
latest_sensor = {}
sensor_history = []

latency_ms = 0
avg_latency = 0

# Yolo Data
DETECTION_DURATION = 5
SAVE_INTERVAL = 60

latest_frame = None
fps = 0
inference_ms = 0
prev_time = time.time()

frame_lock = threading.Lock()

detection_start = None
last_saved = 0
model = YOLO("best.pt")

DB_CONFIG = {
    "host": "127.0.0.1",
    "user": "iot_user",
    "password": "12345",
    "database": "iot_db"
}

def get_db():
    return mysql.connector.connect(**DB_CONFIG)

def load_setpoint():

    global latest_setpoint

    db = get_db()

    cursor = db.cursor(
        dictionary=True
    )

    cursor.execute("""
        SELECT
            suhu,
            hum,
            gas,
            water
        FROM setpoint
        WHERE id=1
    """)

    result = cursor.fetchone()

    if result:

        latest_setpoint.update(result)

    cursor.close()
    db.close()

# MQTT SETUP
MQTT_BROKER = "192.168.1.101"

def on_connect(client, userdata, flags, rc):
    print("MQTT Connected:", rc)
    client.subscribe("iot/sensor")
    client.subscribe("iot/status")
    client.subscribe("iot/setpoint/status")
    client.subscribe("iot/pong")

def publish_server_time():

    timezone = pytz.timezone(
        'Asia/Jakarta'
    )

    while True:

        now = datetime.now()

        data = {

            "hour": now.hour,

            "minute": now.minute,

            "second": now.second

        }

        mqtt_client.publish(

            "iot/time",

            json.dumps(data)

        )

        time.sleep(1)

def save_actuator_history(status):

    try:

        db = get_db()

        cursor = db.cursor()

        realtime = latest_sensor

        query = """
            INSERT INTO actuator_history (

                fan,
                drink,
                lamp,
                feed,
                auto_mode,

                suhu,
                humidity,
                gas,
                water

            )
            VALUES (

                %s,%s,%s,%s,%s,
                %s,%s,%s,%s

            )
        """

        values = (

            status.get("fan", False),
            status.get("drink", False),
            status.get("lamp", False),
            status.get("feed", False),
            status.get("auto", False),

            realtime.get("suhu", 0),
            realtime.get("humidity", 0),
            realtime.get("gas", 0),
            realtime.get("water", 0)

        )

        cursor.execute(query, values)

        db.commit()

        print("History saved")

    except Exception as e:

        print(
            "SAVE ERROR:",
            e
        )

    finally:
        if cursor:
            cursor.close()

        if db:
            db.close()

def on_message(client, userdata, msg):
    global latest_sensor, latest_status, latest_setpoint, latency_ms, avg_latency

    if msg.topic == "iot/pong":

        send_time = int(
            msg.payload.decode()
        )

        latency_ms = (
            int(time.time() * 1000)
            - send_time
        )

        latency_buffer.append(latency_ms)

        avg_latency = sum(latency_buffer) / len(latency_buffer)


    try:
        data = json.loads(msg.payload.decode())
    except:
        print("JSON ERROR")
        return

    if msg.topic == "iot/sensor":
        latest_sensor = data
        latest_sensor["last_update"] = time.time()

        sensor_history.append({

            "suhu": data["suhu"],

            "humidity": data["humidity"],

            "gas": data["gas"],

            "water": data.get("water", 0),

            "created_at": time.time()

        })

        if len(sensor_history) > 20:
            sensor_history.pop(0)


        # simpan ke DB
        db = get_db()
        cursor = db.cursor()

        cursor.execute("""
            INSERT INTO sensor_data
            (suhu, humidity, gas, water)
            VALUES (%s, %s, %s, %s)
        """, (
            data["suhu"],
            data["humidity"],
            data["gas"],
            data.get("water", 0)
        ))

        db.commit()
        cursor.close()
        db.close()

    elif msg.topic == "iot/status":
        latest_status = data
        save_actuator_history(data)
        latest_status["last_update"] = time.time()

    elif msg.topic == "iot/setpoint/status":
        latest_setpoint = data
        latest_setpoint["last_update"] = time.time()



mqtt_client = mqtt.Client()
mqtt_client.on_connect = on_connect
mqtt_client.on_message = on_message

mqtt_client.connect(MQTT_BROKER, 1883, 60)
mqtt_client.loop_start()

load_setpoint()

@app.route('/', defaults={'path': ''})

@app.route('/<path:path>')
def catch_all(path):

    file_path = os.path.join(
        DIST_DIR,
        path
    )

    # kalau file static ada
    if path != "" and os.path.exists(file_path):

        return send_from_directory(
            DIST_DIR,
            path
        )

    # selain itu kirim index.html
    return send_from_directory(
        DIST_DIR,
        'index.html'
    )

@app.route('/all')
def get_all():

    return jsonify({

        "latency": round(avg_latency, 1),

        "detection_status": detection_status,

        "detected_class": detected_class_global,

        "chart": sensor_history,

        "status": latest_status,

        "realtime": latest_sensor,

        "setpoint": latest_setpoint,

        "server_time": time.time()

    })

# DATA SENSOR
@app.route('/api/data')
def get_data():

    interval = int(
        request.args.get(
            'interval',
            60
        )
    )

    db = get_db()

    cursor = db.cursor(
        dictionary=True
    )

    query = f"""
    SELECT

        MIN(id) AS id,

        AVG(suhu) AS suhu,

        AVG(humidity) AS humidity,

        AVG(gas) AS gas,

        AVG(water) AS water,

        DATE_FORMAT(
            MAX(created_at),
            '%Y-%m-%d %H:%i:%s'
        ) AS created_at

    FROM sensor_data

    WHERE created_at >=
        NOW() - INTERVAL 1 DAY

    GROUP BY

        FLOOR(
            UNIX_TIMESTAMP(created_at)
            / ({interval} * 60)
        )

    ORDER BY
        MAX(created_at) DESC
    """

    cursor.execute(query)

    data = cursor.fetchall()

    cursor.close()
    db.close()

    return jsonify(data)

# DATA CONTROL
@app.route('/feed', methods=['POST'])
def feed():
    mqtt_client.publish("iot/control", json.dumps({
        "feed": True
    }))

    return {"status": "ok"}

@app.route('/feed_reset', methods=['POST'])
def feed_reset():
    current_command["feed"] = False
    return {"status": "ok"}


@app.route('/lamp', methods=['POST'])
def lamp():
    state = request.json['state']

    mqtt_client.publish("iot/control", json.dumps({
        "lamp": state
    }))

    return {"status": "ok"}

@app.route('/auto', methods=['POST'])
def auto():
    state = request.json['state']

    mqtt_client.publish("iot/control", json.dumps({
        "auto": state
    }))

    return {"status": "ok"}

@app.route('/fan', methods=['POST'])
def fan():
    state = request.json['state']

    mqtt_client.publish("iot/control", json.dumps({
        "fan": state
    }))

    return {"status": "ok"}

@app.route('/drink', methods=['POST'])
def drink():
    state = request.json['state']

    mqtt_client.publish("iot/control", json.dumps({
        "drink": state
    }))

    return {"status": "ok"}


@app.route('/get-status')
def get_status():
    return {
    **latest_status,
    **latest_sensor,
}

@app.route('/get-setpoint')
def get_setpoint():
    return latest_setpoint


# DATA SETPOINT
@app.route('/setpoint', methods=['POST'])
def set_setpoint():

    data = request.json

    suhu = float(data['suhu'])
    hum = float(data['hum'])
    gas = float(data['gas'])
    water = float(data['water'])

    db = get_db()

    cursor = db.cursor()

    cursor.execute("""
        UPDATE setpoint
        SET suhu=%s,
            hum=%s,
            gas=%s,
            water=%s
        WHERE id=1
    """, (
        suhu,
        hum,
        gas,
        water
    ))

    db.commit()

    cursor.close()
    db.close()

    latest_setpoint.update({
        "suhu": suhu,
        "hum": hum,
        "gas": gas,
        "water": water,
        "last_update": time.time()
    })

    mqtt_client.publish(
        "iot/setpoint",
        json.dumps({
            "suhu": suhu,
            "hum": hum,
            "gas": gas,
            "water": water
        }),
        retain=True
    )

    return {"status": "ok"}

@app.route('/stream')
def stream():

    def generate():

        while True:

            with frame_lock:

                frame = latest_frame

            if frame is None:

                time.sleep(0.1)
                continue

            ret, buffer = cv2.imencode(
                '.jpg',
                frame,
                [
                    cv2.IMWRITE_JPEG_QUALITY,
                    50
                ]
            )

            yield (
                b'--frame\r\n'
                b'Content-Type: image/jpeg\r\n\r\n'
                + buffer.tobytes()
                + b'\r\n'
            )

            time.sleep(0.05)

    return Response(
        generate(),
        mimetype=
        'multipart/x-mixed-replace; boundary=frame'
    )

@app.route('/api/actuator-history')
def actuator_history():

    interval = int(
        request.args.get(
            'interval',
            60
        )
    )

    db = get_db()

    cursor = db.cursor(
        dictionary=True
    )

    query = f"""
    SELECT *

    FROM actuator_history

    WHERE created_at >=
        NOW() - INTERVAL 1 DAY

    AND id IN (

        SELECT MIN(id)

        FROM actuator_history

        WHERE created_at >=
            NOW() - INTERVAL 1 DAY

        GROUP BY

            FLOOR(
                UNIX_TIMESTAMP(created_at)
                / ({interval} * 60)
            )
    )

    ORDER BY created_at DESC
    """

    cursor.execute(query)

    data = cursor.fetchall()

    cursor.close()
    db.close()

    return jsonify(data)

# Yolo
def process_detection(
    frame,
    results,
):

    annotated_frame = results[0].plot()

    global detection_start
    global detected_class_global
    global last_saved
    global detection_status

    detected = False

    detected_class = "Unknown"

    confidence = 0

    # Check Detection

    if len(results[0].boxes) > 0:

        detected = True

        detection_status = "ABNORMAL"

        box = results[0].boxes[0]

        cls_id = int(box.cls[0])

        detected_class = model.names[cls_id]

        detected_class_global = detected_class

        confidence = float(box.conf[0])
    else:
        detection_status = "NORMAL"
        detected_class_global = "-"
    
    # Detection Timer
    if detected:

        if detection_start is None:

            detection_start = time.time()

        duration = (
            time.time() - detection_start
        )
        
        # Show Status
        cv2.putText(
            annotated_frame,
            f'Detecting: {detected_class}',
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            1,
            (0,255,0),
            2
        )

        cv2.putText(
            annotated_frame,
            f'{duration:.1f}s / 5s',
            (20, 80),
            cv2.FONT_HERSHEY_SIMPLEX,
            1,
            (0,255,255),
            2
        )

        # Save Images
        if duration >= DETECTION_DURATION:

            now = time.time()

            # anti spam 1 menit
            if now - last_saved >= SAVE_INTERVAL:

                timestamp = time.strftime(
                    '%Y%m%d_%H%M%S'
                )

                filename = (
                    f'detect_{timestamp}.jpg'
                )

                filepath = os.path.join(
                    LOG_DIR,
                    filename
                )

                cv2.imwrite(
                    filepath,
                    annotated_frame
                )

                print(
                    f'SAVED: {filename}'
                )

                # SAVE MYSQL
                db_queue.put({
                    "filename": filename,
                    "filepath": filepath,
                    "class": detected_class,
                    "confidence": confidence
                })

                last_saved = now

                detection_start = None

    else:

        detection_start = None

    return annotated_frame

def yolo_worker():

    global latest_frame
    global fps
    global prev_time
    global inference_ms

    camera = cv2.VideoCapture(
        0,
        cv2.CAP_DSHOW
    )

    camera.set(
        cv2.CAP_PROP_BUFFERSIZE,
        1
    )

    camera.set(
        cv2.CAP_PROP_FRAME_WIDTH,
        640
    )

    camera.set(
        cv2.CAP_PROP_FRAME_HEIGHT,
        480
    )

    while True:

        success, frame = camera.read()

        if not success:
            time.sleep(1)
            continue

        start_inference = time.time()
        results = model(
            frame,
            imgsz=320,
            conf=0.5,
            verbose=False
        )
        
        inference_ms = (
            time.time()
            - start_inference
        ) * 1000

        current_time = time.time()

        fps = 1 / (current_time - prev_time)

        prev_time = current_time

        annotated = process_detection(
            frame,
            results
        )

        cv2.putText(
            annotated,
            f"FPS: {fps:.1f}",
            (20, 120),
            cv2.FONT_HERSHEY_SIMPLEX,
            1,
            (255, 0, 0),
            2
        )

        cv2.putText(
            annotated,
            f"Inference: {inference_ms:.1f} ms",
            (20, 160),
            cv2.FONT_HERSHEY_SIMPLEX,
            1,
            (0, 165, 255),
            2
        )

        with frame_lock:
            latest_frame = annotated

        time.sleep(0.05)

def db_worker():

    while True:

        data = db_queue.get()
        cursor = None
        db = None

        try:

            db = get_db()

            cursor = db.cursor()

            query = """
            INSERT INTO detection_images (
                image_name,
                image_path,
                detected_class,
                confidence
            )
            VALUES (%s,%s,%s,%s)
            """

            cursor.execute(
                query,
                (
                    data["filename"],
                    data["filepath"],
                    data["class"],
                    data["confidence"]
                )
            )
            db.commit()

        except Exception as e:
            print(e)

        finally:

            if cursor:
                cursor.close()

            if db:
                db.close()

        db_queue.task_done()

@app.route('/api/images')
def images():

    db = get_db()

    cursor = db.cursor(
        dictionary=True
    )

    cursor.execute("""
        SELECT *
        FROM detection_images
        ORDER BY id DESC
        LIMIT 20
    """)

    data = cursor.fetchall()

    cursor.close()
    db.close()

    return jsonify(data)

@app.route('/log_images/<filename>')
def log_images(filename):

    return send_from_directory(
        'log_images',
        filename
    )

@app.route('/delete-image/<int:image_id>',
           methods=['DELETE'])
def delete_image(image_id):

    try:

        db = get_db()

        cursor = db.cursor(
            dictionary=True
        )

        # ambil data image
        cursor.execute("""
            SELECT *
            FROM detection_images
            WHERE id=%s
        """, (image_id,))

        image = cursor.fetchone()

        if not image:

            return jsonify({
                "error": "Image not found"
            }), 404

        # hapus file
        image_path = image["image_path"]

        if os.path.exists(image_path):

            os.remove(image_path)

        # hapus database
        cursor.execute("""
            DELETE FROM detection_images
            WHERE id=%s
        """, (image_id,))

        db.commit()

        cursor.close()
        db.close()

        return jsonify({
            "status": "deleted"
        })

    except Exception as e:

        return jsonify({
            "error": str(e)
        }), 500
    

def publish_ping():

    while True:

        timestamp = int(
            time.time() * 1000
        )

        mqtt_client.publish(
            "iot/ping",
            str(timestamp)
        )

        time.sleep(5)

if __name__ == "__main__":
    threading.Thread(
        target=yolo_worker,
        daemon=True
    ).start()

    threading.Thread(
        target=db_worker,
        daemon=True
    ).start()

    threading.Thread(
        target=publish_server_time,
        daemon=True
    ).start()

    threading.Thread(
        target=publish_ping,
        daemon=True
    ).start()
    
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False,
        threaded=True
    )