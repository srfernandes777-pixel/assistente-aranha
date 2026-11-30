require "json"
require_relative "util"
class Loja
  def vender(id)
    User.where("id = #{id}")
    if id == 1 && ok?
      puts id
    end
    system("ls #{id}")
    registrar(id)
  end

  def registrar(x)
    begin
      eval(x)
    rescue
    end
  end
end
