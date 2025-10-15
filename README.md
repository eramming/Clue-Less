# Clue-Less
An online multiplayer game inspired by Clue, built as a semester project. Players move across a digital board, gather clues, and solve the mystery. The project emphasizes software engineering practices—project management, testing, QA, and configuration management—while showcasing collaborative development.


## How To Run
Install `pipenv` virtual environment manager.

`pip install pipenv`

Install needed packages using `pipenv` tool.

`pipenv install`

Enter your virtual environment.

`pipenv shell`

Launch the server. It auto-restarts when you make changes.

`cd ./backend`

`uvicorn main:app --reload`
