from .learning_coordinator import LearningCoordinator

__all__ = ["LearningCoordinator"]

from .limpeza_fabrica import limpar as _limpar

_limpar()  # antes de qualquer módulo ler os dados aprendidos
