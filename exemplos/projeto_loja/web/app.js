import { formatar, Moeda } from "./util.js";
import api from "./api";
export function iniciar() { const m = new Moeda(); return formatar(api.buscar()); }
