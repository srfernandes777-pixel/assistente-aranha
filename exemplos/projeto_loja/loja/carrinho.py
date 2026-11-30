from loja.modelos.produto import Produto, desconto
from . import util
import os

class Carrinho:
    def __init__(self):
        self.itens = []
    def adicionar(self, nome, preco):
        p = Produto(nome, preco)
        self.itens.append(p)
        util.registrar(nome)
        return desconto(p, 0.1)
