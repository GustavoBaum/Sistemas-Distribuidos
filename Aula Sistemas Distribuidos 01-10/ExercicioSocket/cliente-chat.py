from socket import *

serverHost = '127.0.0.1'
serverPort = 50009

sockobj = socket(AF_INET, SOCK_STREAM)
sockobj.connect((serverHost, serverPort))

while True:
    # Cliente envia a primeira mensagem
    msg = input('Cliente: ')
    sockobj.send(msg.encode())
    if msg.lower() == 'sair':
        break

    # Aguarda a resposta do servidor
    data = sockobj.recv(1024)
    if not data or data.decode().lower() == 'sair':
        print("Servidor encerrou o chat.")
        break
    print(f'Servidor: {data.decode()}')

sockobj.close()