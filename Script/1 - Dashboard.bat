@echo off
REM Obtém o diretório atual do script .bat
set SCRIPT_DIR=%~dp0

REM Define o nome do script Streamlit
set SCRIPT_NAME=app_refatorada_d.py

echo Iniciando o aplicativo Streamlit no diretorio: %SCRIPT_DIR%
echo Executando: streamlit run "%SCRIPT_DIR%%SCRIPT_NAME%"
echo.

REM Executa o Streamlit. O uso de "python -m streamlit" é recomendado 
REM para garantir que o Streamlit do ambiente Python correto seja usado.
python -m streamlit run "%SCRIPT_DIR%%SCRIPT_NAME%"

REM Se o comando acima falhar (por exemplo, se o Streamlit não estiver no PATH, 
REM mas a pasta 'Scripts' estiver), o bloco de erro abaixo pode ser útil.
IF ERRORLEVEL 1 (
    echo.
    echo Tentativa usando apenas "streamlit run" falhou (Verifique se o Streamlit esta instalado e no PATH).
)

REM Mantém a janela do prompt aberta até que você pressione uma tecla
pause