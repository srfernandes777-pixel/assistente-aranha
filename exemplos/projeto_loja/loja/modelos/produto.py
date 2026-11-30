class Produto:
    def __init__(self, nome, preco):
        self.nome, self.preco = nome, preco

def desconto(p, pct):
    return p.preco * (1 - pct)
