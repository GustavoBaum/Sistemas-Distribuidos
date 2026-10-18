from xmlrpc.server import SimpleXMLRPCServer
from xmlrpc.server import SimpleXMLRPCRequestHandler

class RequestHandler(SimpleXMLRPCRequestHandler):
    rpc_paths = ('/RPC2',)

with SimpleXMLRPCServer(('localhost', 8005), requestHandler=RequestHandler) as server:
    server.register_introspection_functions()

    def calcular_tudo(x, y):
        soma = x + y
        sub = x - y
        mult = x * y
        div = x / y if y != 0 else "Divisão por zero não permitida"
        pot = x ** y
        return {
            "Soma": soma,
            "Subtração": sub,
            "Multiplicação": mult,
            "Divisão": div,
            "Potência": pot
        }

    server.register_function(calcular_tudo, 'calcular')
    print("Servidor RPC a rodar na porta 8005...")
    server.serve_forever()