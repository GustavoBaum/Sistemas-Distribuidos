import asyncio
import websockets
import json

async def somar(websocket):
    print("Cliente conectado!")
    try:
        # Fica a escutar mensagens enviadas pelo cliente
        async for message in websocket:
            print(f"Dados recebidos do cliente: {message}")
            
            # Converte a mensagem JSON recebida do navegador
            dados = json.loads(message)
            num1 = float(dados.get('num1', 0))
            num2 = float(dados.get('num2', 0))
            
            # Realiza o cálculo
            resultado = num1 + num2
            resposta = f"A soma de {num1} + {num2} é: {resultado}"
            
            # Envia o resultado de volta ao cliente
            await websocket.send(resposta)
            
    except websockets.exceptions.ConnectionClosed:
        print("Cliente desconectado.")

async def main():
    # Inicia o servidor WebSocket na porta 5678
    async with websockets.serve(somar, "127.0.0.1", 5678):
        print("Servidor WebSocket ativo em ws://127.0.0.1:5678")
        print("Aguardando conexões e dados...")
        await asyncio.Future()  # Mantém o servidor a rodar de forma assíncrona

if __name__ == "__main__":
    asyncio.run(main())