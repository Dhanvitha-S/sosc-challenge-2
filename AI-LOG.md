## 1. Tool and model:
- Open code
- Model name: DeepSeek V4.1 Flash 1214 
- Hugging face link: https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1214

## 2. Best prompt:
(SHORTENED-full version is in ai-session)
```
(make a plan, dont start to write the code yet) 
so what i planned is to build a tool called 
"Ready to PR?
" which is a python script run in terminal. 
this tool is for the
beginners who are likely to make avoidable and 
silly mistakes during their pr.
basically the tool checks for 5 things:

1.check- Working on main or master	 result-FAIL
2.check-Behind the original project result-WARN
3.check-Secret files, like .env or .pem	,FAIL
4.check-Junk folders, like node_modules 
or__pycache__,	FAIL
5.check - Leftover conflict marks, like 
<<<<<<<, result - FAIL
if no problem then PASS
The five checks and the ai part are just 
advives not the blockers.and also along with 
the results the commands to fix the 
problem must also be given and also note that 
the tool must just give the command not run it.
Each warn/fail/ should dispaly 
things-what is wrong, why it matters in simple 
words,how to fix it with the command. for ex: 
[FAIL] You are working on main.
Why:  Each PR should have its own branch.
Fix:  git switch -c my-fix
Rules or instuctions :
1. No extra packages: use only Python and Git.
6. Keep the code small and simple, because i 
have to explain it in the interview round.
7. After the plan, build one check at a time.
```
The above prompt was more helpful (it was also 
the first prompt), because the AI model was 
able to understand what the tool is 
supposed to do rather than just assuming 
things. Also I had asked AI to first plan the 
project and then to build it.

## 3. When was AI wrong?
AI model (Deepseek in opencode) had set 
meta-llama/llama-3.3-70b-instruct:free as the 
default model in the code for the bonus 
challenge.But later when I ran a real test , 
the OpenRouter gave a HTTP 404 error (which 
means not found,the error came because the ai 
model was not listed in the OpenRouter's list).
Then I used other AI tool (claude and google) 
to find an appropriate AI model-nvidia/nemotron-3.5-super-vl:free.Then it worked.

## 4. An important decision:
The decision- Removing some unnecessary checks 
(8 checks became 5)like 

- 1."too many files changed(more than 20)"-> this doesnt always mean something is wrong.
- 2."Forgot to commit", "No new commits"- these are shown by git itself. 

## Other tools:
I made use of other tools (claude and google) to get the links of sources where i can find the problems faced by beginners while using git and github.Used claude to get the commands to save my code versions in git and github and also to get the test commands.