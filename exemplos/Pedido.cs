using System;
using System.Data.SqlClient;
namespace Loja {
    public class Pedido {
        private string apiKey = "abcd1234efgh5678";
        public async void Processar(int id) {
            var cmd = new SqlCommand("SELECT * FROM pedidos WHERE id = " + id);
            var r = BuscarAsync().Result;
            try { Calcular(id); } catch (Exception) { }
            Console.WriteLine(r);
        }
        private int Calcular(int x) { if (x > 1 && x < 10) return x; return 0; }
        private System.Threading.Tasks.Task<int> BuscarAsync() => null;
    }
}
