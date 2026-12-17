"""Pruebas del reloj virtual y reanudación MICELIO-60D; validación de métricas acumuladas."""
import json, os, tempfile, unittest
from experimentos import micelio_60d

class TestMicelio60D(unittest.TestCase):
    def test_reloj_y_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=os.path.join(tmp,"run")
            result=micelio_60d.ejecutar(2,2,91,out,False,4,4)
            self.assertEqual(result["estado"],"completado")
            self.assertEqual(result["generaciones_alcanzadas"],4)
            with open(os.path.join(out,"checkpoint.json"),encoding="utf-8") as f:
                self.assertEqual(json.load(f)["dia_virtual"],2)
    def test_reanudar_no_duplica_dias(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=os.path.join(tmp,"run")
            micelio_60d.ejecutar(1,1,92,out,False,4,4)
            result=micelio_60d.ejecutar(2,1,92,out,True,4,4)
            self.assertEqual(result["generaciones_alcanzadas"],2)
            with open(os.path.join(out,"diario.jsonl"),encoding="utf-8") as f:
                self.assertEqual(len(f.readlines()),2)

if __name__=="__main__": unittest.main()
