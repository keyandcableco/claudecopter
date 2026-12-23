import re
TOK = re.compile(r'\s*(\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+)', re.S)
class Sym(str):  # bare atom
    pass
def parse(text):
    stack=[[]]; pos=0; n=len(text)
    for m in TOK.finditer(text):
        t=m.group(1)
        if t=='(':
            stack.append([])
        elif t==')':
            x=stack.pop(); stack[-1].append(x)
        elif t[0]=='"':
            stack[-1].append(re.sub(r'\\(.)', lambda m: {'n':'\n','t':'\t'}.get(m.group(1), m.group(1)), t[1:-1]))
        else:
            stack[-1].append(Sym(t))
    return stack[0][0]
def q(s):
    return '"'+str(s).replace('\\','\\\\').replace('"','\\"').replace('\n','\\n').replace('\t','\\t')+'"'
def dump(e, ind=0):
    if isinstance(e, list):
        if not e: return '()'
        simple = all(not isinstance(x,list) for x in e)
        if simple:
            return '('+' '.join(dump(x) for x in e)+')'
        out='('+dump(e[0])
        for x in e[1:]:
            if isinstance(x,list):
                out+='\n'+'\t'*(ind+1)+dump(x,ind+1)
            else:
                out+=' '+dump(x)
        return out+'\n'+'\t'*ind+')'
    if isinstance(e, Sym): return str(e)
    if isinstance(e,(int,float)):
        return ('%.4f'%e).rstrip('0').rstrip('.') if isinstance(e,float) else str(e)
    return q(e)
def find(e, head):
    return [x for x in e if isinstance(x,list) and x and x[0]==head]
def find1(e, head):
    r=find(e,head); return r[0] if r else None
