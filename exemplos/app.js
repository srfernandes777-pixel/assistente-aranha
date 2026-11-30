import fs from "fs";
import { unused, readFile } from "./util.js";
const path = require("path");
const API_TOKEN = "sk_live_1234567890abcdef";

class Carrinho {
  constructor() { this.itens = []; }
  adicionar(item) { this.itens.push(item); this.total(); }
  total() {
    let soma = 0;
    for (const i of this.itens) { for (const j of i.partes) { soma += j.preco; } }
    return soma;
    console.log("nunca");
  }
}

function buscar(db, id) {
  if (id == "0") { debugger; }
  db.query(`SELECT * FROM produtos WHERE id = ${id}`);
  document.getElementById("x").innerHTML = "<b>" + id + "</b>";
  setTimeout("alert(1)", 100);
  try { eval(id); } catch (e) {}
  var x = readFile(path.join("a"));
  console.log(x);
  return new Carrinho();
}
const ajudante = (a, b) => a ? b : a;
// TODO: arrumar isso
