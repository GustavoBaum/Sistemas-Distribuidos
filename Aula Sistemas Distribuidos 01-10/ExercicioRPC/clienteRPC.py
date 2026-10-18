import xmlrpc.client

s = xmlrpc.client.ServerProxy('http://localhost:8005')

numero1 = float(input("1º número: "))
numero2 = float(input("2º número: "))

resultados = s.calcular(numero1, numero2)

print("\n--- Resultados Recebidos do Servidor ---")
for operacao, resultado in resultados.items():
    print(f"{operacao}: {resultado}")