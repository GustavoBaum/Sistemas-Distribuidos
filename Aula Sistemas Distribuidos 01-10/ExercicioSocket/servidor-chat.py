from socket import *

meuHost = '127.0.0.1'
minhaPort = 50009

sockobj = socket(AF_INET, SOCK_STREAM)
sockobj.bind((meuHost, minhaPort))
sockobj.listen(1)

print("Aguardando conexão...")
conexao, endereco = sockobj.accept()
print('Conectado por:', endereco)

while True:
    # Recebe a mensagem do cliente
    data = conexao.recv(1024)
    if not data or data.decode().lower() == 'sair':
        print("Cliente encerrou o chat.")
        break
    print(f'Cliente: {data.decode()}')

    # Envia a resposta do servidor
    resposta = input('Servidor: ')
    conexao.send(resposta.encode())
    if resposta.lower() == 'sair':
        break

conexao.close()
sockobj.close()