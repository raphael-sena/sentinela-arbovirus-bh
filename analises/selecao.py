"""Comparação de algoritmos usada para escolher o modelo. Só enxerga 2013 a 2022.

Uso: uv run python -m analises.selecao
"""
import warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd, lightgbm as lgb
from sklearn.metrics import f1_score, recall_score
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sentinela import config as c, atributos as a, semana
s=a.serie_semanal(); assert all(semana.codigo_se(d.date())==v for d,v in s.se.items()); print('SE ok',len(s))
s=s[s.index<'2023-01-01']
base=dict(verbose=-1,seed=7,num_threads=4,min_child_samples=10,num_leaves=7,learning_rate=.05,feature_fraction=.6,bagging_fraction=.8,bagging_freq=1)
rf=dict(base,boosting='rf',num_leaves=15,min_child_samples=5,bagging_fraction=.63)
def clf(p,bal,n=150):
    def f(X,y,Xt,x0):
        k=a.classe(y); w=(len(k)/(3*np.bincount(k,minlength=3)))[k]**bal if bal else None
        return lgb.train(dict(p,objective='multiclass',num_class=3),lgb.Dataset(X,k,weight=w),n).predict(Xt).argmax(1)
    return f
def reg(p,n=150):
    def f(X,y,Xt,x0):
        m=lgb.train(dict(p,objective='l2'),lgb.Dataset(X,np.log1p(y)-X.inc_0),n)
        return a.classe(np.expm1(Xt.inc_0+m.predict(Xt)))
    return f
def ridge(X,y,Xt,x0):
    m=make_pipeline(SimpleImputer(),StandardScaler(),Ridge(5)).fit(X,np.log1p(y)-X.inc_0); return a.classe(np.expm1(Xt.inc_0+m.predict(Xt)))
def logit(X,y,Xt,x0):
    return make_pipeline(SimpleImputer(),StandardScaler(),LogisticRegression(C=.3,max_iter=2000,class_weight='balanced')).fit(X,a.classe(y)).predict(Xt)
C={'persist':lambda X,y,Xt,x0:a.classe(x0),'gbdt':clf(base,0),'gbdt_bal':clf(base,.5),'rf':clf(rf,0),'rf_bal':clf(rf,.5),'reg_gbdt':reg(base),'reg_rf':reg(rf),'ridge':ridge,'logit_bal':logit}
for h in c.HORIZONTES:
    X=a.montar(s,h); y=a.alvo(s,h); ano=(X.index+pd.Timedelta(weeks=h)).year; ok=X.inc_3.notna()&y.notna()&X.cresc_4.notna()
    for n,f in C.items():
        P,Y=[],[]
        for A in c.ANOS_SELECAO:
            tr=ok&(ano<A); te=ok&(ano==A)
            P+=list(f(X[tr],y[tr],X[te],s.incidencia[te])); Y+=list(a.classe(y[te]))
        P,Y=np.array(P),np.array(Y)
        print(h,f'{n:10s} F1 {f1_score(Y,P,average="macro"):.3f} rec', recall_score(Y,P,average=None).round(2), 'acc',(P==Y).mean().round(3))
