"""Small loopback RFC6455 progress reader; disconnects never imply failed generation."""
import base64
import hashlib
import json
import os
import socket
import struct
import time
from urllib.parse import urlsplit, quote


def observe(url, token, timeout=1.0):
    address=urlsplit(url)
    key=base64.b64encode(os.urandom(16)).decode()
    with socket.create_connection((address.hostname,address.port or 80),timeout=timeout) as sock:
        sock.settimeout(timeout)
        path=(address.path.rstrip('/')+'/ws?clientId='+quote(token))
        sock.sendall((f'GET {path} HTTP/1.1\r\nHost: {address.netloc}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n').encode())
        header=bytearray()
        while not header.endswith(b'\r\n\r\n'):
            b=sock.recv(1)
            if not b or len(header)>16384:
                raise ValueError('Invalid websocket handshake')
            header.extend(b)
        lines=header.decode().split('\r\n')
        headers={line.split(':',1)[0].lower():line.split(':',1)[1].strip() for line in lines[1:] if ':' in line}
        expected=base64.b64encode(hashlib.sha1((key+'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
        if ' 101 ' not in lines[0] or headers.get('sec-websocket-accept')!=expected:
            raise ValueError('Websocket handshake rejected')
        def receive(n):
            data=bytearray()
            while len(data)<n:
                part=sock.recv(n-len(data))
                if not part:
                    raise OSError('Websocket disconnected')
                data.extend(part)
            return bytes(data)
        deadline=time.monotonic()+timeout
        fragments=bytearray()
        text_message=False
        while time.monotonic()<deadline:
            first,second=receive(2)
            final,opcode=bool(first&128),first&15
            size=second&127
            if size==126: size=struct.unpack('!H',receive(2))[0]
            elif size==127: size=struct.unpack('!Q',receive(8))[0]
            if size>8*1024*1024 or second&128:
                raise ValueError('Unsupported server frame')
            payload=receive(size)
            if opcode==8: return None
            if opcode==9:
                mask=os.urandom(4)
                sock.sendall(bytes([138,128|len(payload)])+mask+bytes(b^mask[i%4] for i,b in enumerate(payload)))
                continue
            if opcode in (1,2):
                fragments=bytearray(); text_message=opcode==1
            if opcode in (0,1,2):
                fragments.extend(payload)
                if len(fragments)>8*1024*1024: raise ValueError('Message too large')
                if final and text_message:
                    event=json.loads(fragments)
                    if event.get('data',{}).get('prompt_id'):
                        return event
        return None
