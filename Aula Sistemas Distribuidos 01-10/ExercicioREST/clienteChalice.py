import requests

BASE_URL = "https://mrl0vy3w26.execute-api.sa-east-1.amazonaws.com/api"

def main():
    op = input("Informe a operação: [soma] [sub] [div] [mult]: ").strip().lower()
    op = op.replace('[', '').replace(']', '')
    print(f"operação: {op}")
    
    val1 = input("Informe o valor 1: ").strip()
    val2 = input("Informe o valor 2: ").strip()

    url = f"{BASE_URL}/{op}/{val1}/{val2}"
    
    try:
        response = requests.get(url)
        if response.status_code == 200:
            print(response.text)
        else:
            print(f"Erro na requisição. Código: {response.status_code}")
    except Exception as e:
        print(f"Erro ao conectar com a API: {e}")

    print("Fim...")

if __name__ == "__main__":
    main()