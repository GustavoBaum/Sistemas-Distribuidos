import socket
import time

host = 'localhost'
port = 6001

s = socket.socket()
s.bind((host, port))
s.listen(1)

print("Aguardando cliente...")
conn, addr = s.accept()
print('Conectado por:', addr)

# 1. Envia 'teste.xlsx' para o cliente
filename = 'teste.xlsx'
with open(filename, 'rb') as f:
    data = f.read(1024 * 16)
    while data:
        conn.send(data) 
        data = f.read(1024 * 16)
print('Envio do arquivo original concluído.')

# 2. Recebe o arquivo editado 'FT_teste.xlsx' de volta do cliente
conn.shutdown(socket.SHUT_WR) # Sinaliza fim do envio

with open('FT_teste.xlsx', 'wb') as f:
    while True:
        data = conn.recv(1024 * 16)
        if not data:
            break
        f.write(data)
print('Arquivo editado recebido e gravado como FT_teste.xlsx!')

conn.close()
s.close()
