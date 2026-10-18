import socket
import time

host = 'localhost'
port = 6001

s = socket.socket()
s.connect((host, port))

# 1. Recebe 'teste.xlsx' e guarda como 'FT_arquivo_recebido.xlsx'
with open('FT_arquivo_recebido.xlsx', 'wb') as f:
    while True:
        data = s.recv(1024 * 16)
        if not data:
            break
        f.write(data)
print('Arquivo recebido com sucesso!')

# Simula tempo para alteração/edição manual ou automática do arquivo
print('Aguardando 10 segundos para modificação do arquivo...')
time.sleep(10)

# 2. Reconecta ou reutiliza para devolver o arquivo alterado
s_devolucao = socket.socket()
s_devolucao.connect((host, port))

with open('FT_arquivo_recebido.xlsx', 'rb') as f:
    data = f.read(1024 * 16)
    while data:
        s_devolucao.send(data)
        data = f.read(1024 * 16)

print('Arquivo modificado devolvido com sucesso!')
s_devolucao.close()

