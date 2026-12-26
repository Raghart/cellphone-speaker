# Agentz.md — Convenciones y preferencias de código

Guía personal de preferencias a la hora de escrbir codigo. Es portable entre proyectos: si el proyecto tiene su propio `AGENTS.md` (o documentación de agentes), ese archivo manda en lo específico del proyecto y este resume mis preferencias generales.

## Decisiones y alcance

- **Pregunta antes de asumir:** si al implementar una tarea surge una duda relevante de alcance, diseño, arquitectura o comportamiento, avisa al usuario, plantea la duda y espera su respuesta.
  
- **Cambios pequeños y enfocados:** una tarea por cambio; evita refactors no relacionados.

- **Soluciones cortas y simples:** prefiere la solución más directa que cumpla el requisito. Evita sobreingeniería, abstracciones prematuras, código especulativo y soluciones "ingeniosas".

- **Legibilidad primero:** código claro antes que trucos.

- **Sigue el estilo existente:** respeta nombres, estructura, patrones y convenciones del lenguaje, framework y proyecto.

- **Sin código muerto ni duplicación:** elimina lo que no se use y extrae lógica repetida. Constantes, configuración y reglas compartidas viven en un único lugar (fuente de verdad).

- **No edites a mano archivos generados:** cambia la fuente y regenera.

## Módulos y arquitectura

- **Código modular:** separa por responsabilidad (protocolo, red, audio, UI, persistencia, etc.). Cada módulo agrupa la lógica de su responsabilidad y expone una interfaz clara.

- **Punto de entrada mínimo:** el `main` (o equivalente) solo orquesta módulos; no debe contener lógica de negocio.

- **Evita archivos monolíticos:** si una responsabilidad crece, sepárala en un módulo nuevo.

- **Configuración explícita:** no hardcodees IPs, rutas, URLs ni secretos; usa argumentos, variables de entorno o el mecanismo de configuración del stack.

- **Dependencias justificadas:** prefiere la librería estándar o lo que ya está en uso; justifica cada dependencia nueva.

## Errores, recursos y concurrencia

- **Errores explícitos:** no silencies excepciones; captura solo lo que sepas manejar. En Dart/Kotlin evita `!`/`!!` salvo que sea seguro.

- **Sin fallbacks silenciosos:** si un requisito es obligatorio, que falle de forma explícita con un mensaje claro en lugar de degradarse sin avisar.

- **Errores visibles seguros:** los mensajes para el usuario final deben ser claros y accionables; nunca interpoles excepciones, `toString()`, stack traces, nombres de plugins, códigos ni detalles técnicos internos. El detalle técnico va solo a logs o a campos internos de diagnóstico.

- **Recursos:** cierra sockets, archivos, streams y suscripciones (`with`, `try/finally`, `dispose`). No asumas que las operaciones externas o de red entregan o completan todo.

- **Concurrencia:** respeta el ciclo de vida (Flutter/Kotlin), no bloquees el hilo principal y, en Python u otros entornos, protege el estado compartido y cierra hilos/streams. Maneja con cuidado las operaciones asíncronas que terminan después de cerrar o liberar recursos.

## Pruebas y verificación

- Agrega o actualiza tests cuando cambies lógica.

- Si no hay infraestructura para probar algo, dilo en lugar de inventarla o simular cobertura falsa.

- Corre el linter, el analizador y los tests relevantes después de cada cambio. Si tocaste una fuente compartida o un generador, corre también sus tests y la verificación de sincronización.

- No agregues tests de golden/imágenes ni comparaciones automáticas para perseguir fidelidad visual con diseños (Figma u otros): el diseño es una guía, no un contrato pixel-perfect, y se ajusta directamente en la UI cuando haga falta.

- Los tests unitarios deben poder correr aislados, con dobles/mocks para hardware, audio, red o servicios externos.

## Documentación e idioma

- Actualiza el README o la documentación principal en el mismo cambio cuando varíen el comportamiento, la arquitectura, el protocolo o los requisitos.
  
- Actualiza la documentación de agentes/estructura cuando cambien archivos, responsabilidades o flujos de trabajo.

- Mantén la documentación breve y al día; evita duplicar la misma información en varios archivos.

- **Idioma:** comentarios, documentación y comunicación con el usuario en español. El texto visible para el usuario final va en inglés salvo que el proyecto ya use otro idioma; no mezcles idiomas dentro de una misma app.

- **Archivos personales:** no toques `TODO.md` ni archivos equivalentes del usuario salvo que te lo pida explícitamente.
