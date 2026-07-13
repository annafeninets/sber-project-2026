# test_connection.py
import socket
import psycopg

try:
    # Test if port is open
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    result = sock.connect_ex(('localhost', 5432))
    sock.close()
    
    if result == 0:
        print("Port 5432 is open")
    else:
        print(f"Port 5432 is closed (error: {result})")
        
    # Try connecting with psycopg
    conn = psycopg.connect("host=localhost port=5432 dbname=postgres user=postgres password=postgres")
    print("Connection successful!")
    conn.close()
    
except Exception as e:
    print(f"Connection failed: {e}")