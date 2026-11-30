#include <vector>
using namespace std;
class Motor : public Base {
public:
    void ligar(int x) { for (auto v : itens) { aquecer(v); this->checar(); } }
    void checar();
private:
    void aquecer(int v) { if (v > 1 || v < 0) { throw 1; } }
    vector<int> itens;
};
void Motor::checar() { goto fim; fim: return; }
