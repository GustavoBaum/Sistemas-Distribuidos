import sqlite3

conn = sqlite3.connect('aula.db')
c = conn.cursor()

# 1. Criar Tabela
c.execute("""
CREATE TABLE IF NOT EXISTS Alunos (
    Nome TEXT,
    Matricula INTEGER,
    Idade INTEGER,
    Ingresso INTEGER,
    Situacao TEXT
)
""")

# 2. Inserir Dados
novos_alunos = [
    ('João', 10114385, 28, 2022, 'Formado'),
    ('Pedro', 13100001, 25, 2020, 'Trancamento'),
    ('Maísa', 11280821, 26, 2023, 'Cursando'),
    ('Patrick', 14204123, 24, 2022, 'Desistiu')
]

c.executemany("INSERT INTO Alunos VALUES (?, ?, ?, ?, ?)", novos_alunos)
conn.commit()

# CONSULTAS / FILTROS

print("1 - Quem trancou o curso?")
c.execute("SELECT Nome FROM Alunos WHERE Situacao = 'Trancamento'")
print(c.fetchall())

print("\n2 - Quem entrou após 2012?")
c.execute("SELECT Nome, Ingresso FROM Alunos WHERE Ingresso > 2012")
print(c.fetchall())

print("\n3 - Qual a idade de Patrick?")
c.execute("SELECT Idade FROM Alunos WHERE Nome = 'Patrick'")
print(c.fetchall())

print("\n4 - Alterar o nome de Pedro para Carlos (UPDATE)")
c.execute("UPDATE Alunos SET Nome = 'Carlos' WHERE Nome = 'Pedro'")
conn.commit()

# Verificação do UPDATE
c.execute("SELECT * FROM Alunos")
print("\nBase atualizada:")
for row in c.fetchall():
    print(row)

c.close()
conn.close()