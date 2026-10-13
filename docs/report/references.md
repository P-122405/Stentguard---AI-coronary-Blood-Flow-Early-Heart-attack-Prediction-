# StentGuard Project Report — References

IEEE citation style. Numbers are the order of first citation planned in
`docs/report/outline.md`; renumber if the chapter text cites them in a
different order.

No entry is currently marked **VERIFY** (see the verification log at the
end). Software entries
are web references; fill in the access date when the report is finalised.

The repository's own `docs/mathematical_model.md` §6 tags several default
parameters (vessel radius, blood viscosity) as "LITERATURE-INSPIRED ... exact
citation TO BE SOURCED". References [7] and [8] below are textbook sources
suitable for those order-of-magnitude values; the report should say they
support the order of magnitude, not that the defaults were fitted to them.

## Coronary stenosis haemodynamics

[1] K. L. Gould, K. Lipscomb, and G. W. Hamilton, "Physiologic basis for
assessing critical coronary stenosis: Instantaneous flow response and
regional distribution during coronary hyperemia as measures of coronary flow
reserve," *Am. J. Cardiol.*, vol. 33, no. 1, pp. 87–94, 1974.

[2] D. F. Young and F. Y. Tsai, "Flow characteristics in models of arterial
stenoses—I. Steady flow," *J. Biomech.*, vol. 6, no. 4, pp. 395–410, 1973.

## Fractional flow reserve

[3] N. H. J. Pijls, B. de Bruyne, K. Peels, P. H. van der Voort, H. J. R. M.
Bonnier, J. Bartunek, and J. J. Koolen, "Measurement of fractional flow
reserve to assess the functional severity of coronary-artery stenoses,"
*N. Engl. J. Med.*, vol. 334, no. 26, pp. 1703–1708, 1996.

[4] P. A. L. Tonino, B. de Bruyne, N. H. J. Pijls, U. Siebert, F. Ikeno,
M. van 't Veer, V. Klauss, G. Manoharan, T. Engstrøm, K. G. Oldroyd, P. N. Ver
Lee, P. A. MacCarthy, and W. F. Fearon, "Fractional flow reserve versus
angiography for guiding percutaneous coronary intervention," *N. Engl. J.
Med.*, vol. 360, no. 3, pp. 213–224, 2009.

## In-stent restenosis

[5] G. D. Dangas, B. E. Claessen, A. Caixeta, E. A. Sanidas, G. S. Mintz, and
R. Mehran, "In-stent restenosis in the drug-eluting stent era," *J. Am. Coll.
Cardiol.*, vol. 56, no. 23, pp. 1897–1907, 2010.

[6] R. A. Byrne, M. Joner, and A. Kastrati, "Stent thrombosis and restenosis:
What have we learned and where are we going? The Andreas Grüntzig Lecture ESC
2014," *Eur. Heart J.*, vol. 36, no. 47, pp. 3320–3331, 2015,
doi: 10.1093/eurheartj/ehv511.

## Hagen–Poiseuille flow and vascular biomechanics

[7] Y. C. Fung, *Biomechanics: Circulation*, 2nd ed. New York, NY, USA:
Springer, 1997.

[8] W. W. Nichols, M. F. O'Rourke, and C. Vlachopoulos, *McDonald's Blood
Flow in Arteries: Theoretical, Experimental and Clinical Principles*, 6th ed.
London, U.K.: Hodder Arnold, 2011.

[9] S. P. Sutera and R. Skalak, "The history of Poiseuille's law," *Annu.
Rev. Fluid Mech.*, vol. 25, pp. 1–19, 1993.

## Reduced-order (0D/1D) cardiovascular models and CFD

[10] Y. Shi, P. Lawford, and R. Hose, "Review of zero-D and 1-D models of
blood flow in the cardiovascular system," *Biomed. Eng. Online*, vol. 10,
Art. no. 33, 2011.

[11] N. Westerhof, J.-W. Lankhaar, and B. E. Westerhof, "The arterial
Windkessel," *Med. Biol. Eng. Comput.*, vol. 47, no. 2, pp. 131–141, 2009.

[12] L. Formaggia, A. Quarteroni, and A. Veneziani, Eds., *Cardiovascular
Mathematics: Modeling and Simulation of the Circulatory System* (MS&A, vol.
1). Milan, Italy: Springer, 2009.

[13] P. D. Morris, A. Narracott, H. von Tengg-Kobligk, D. A. Silva Soto,
S. Hsiao, A. Lungu, P. Evans, N. W. Bressloff, P. V. Lawford, D. R. Hose, and
J. P. Gunn, "Computational fluid dynamics modelling in cardiovascular
medicine," *Heart*, vol. 102, no. 1, pp. 18–28, 2016.

[14] C. A. Taylor, T. A. Fonte, and J. K. Min, "Computational fluid dynamics
applied to cardiac computed tomography for noninvasive quantification of
fractional flow reserve: Scientific basis," *J. Am. Coll. Cardiol.*, vol. 61,
no. 22, pp. 2233–2241, 2013.

## Machine learning

[15] L. Itu, S. Rapaka, T. Passerini, B. Georgescu, C. Schwemmer, M. Schoebinger,
T. Flohr, P. Sharma, and D. Comaniciu, "A machine-learning approach for
computation of fractional flow reserve from coronary computed tomography,"
*J. Appl. Physiol.*, vol. 121, no. 1, pp. 42–52, 2016.

[16] L. Breiman, "Random forests," *Mach. Learn.*, vol. 45, no. 1, pp. 5–32,
2001.

[17] F. Pedregosa, G. Varoquaux, A. Gramfort, V. Michel, B. Thirion,
O. Grisel, M. Blondel, P. Prettenhofer, R. Weiss, V. Dubourg, J. Vanderplas,
A. Passos, D. Cournapeau, M. Brucher, M. Perrot, and É. Duchesnay,
"Scikit-learn: Machine learning in Python," *J. Mach. Learn. Res.*, vol. 12,
pp. 2825–2830, 2011.

[18] G. W. Brier, "Verification of forecasts expressed in terms of
probability," *Mon. Weather Rev.*, vol. 78, no. 1, pp. 1–3, 1950.

## Software frameworks

[19] S. Ramírez, "FastAPI." [Online]. Available:
https://fastapi.tiangolo.com/ (accessed Oct. 13, 2026).

[20] Meta Platforms, Inc., "React." [Online]. Available: https://react.dev/
(accessed Oct. 13, 2026).

## Physiological parameters

[21] J. T. Dodge, Jr., B. G. Brown, E. L. Bolson, and H. T. Dodge, "Lumen diameter of normal human coronary arteries. Influence of age, sex, anatomic variation, and left ventricular hypertrophy or dilation," *Circulation*, vol. 86, no. 1, pp. 232–246, 1992, doi: 10.1161/01.cir.86.1.232.

[22] D. Nanchen, "Resting heart rate: what is normal?" *Heart*, vol. 104, no. 13, pp. 1048–1049, 2018, doi: 10.1136/heartjnl-2017-312731.

[23] K. Fox, J. S. Borer, A. J. Camm, et al., "Resting heart rate in cardiovascular disease," *J. Am. Coll. Cardiol.*, vol. 50, no. 9, pp. 823–830, 2007, doi: 10.1016/j.jacc.2007.04.079.

[24] D. N. Ku, "Blood flow in arteries," *Annu. Rev. Fluid Mech.*, vol. 29, pp. 399–434, 1997, doi: 10.1146/annurev.fluid.29.1.399.

---

**Count:** 24 references; 0 marked VERIFY.

**Verification log (Chapter 5 citations; update for Part 11e).** [21] was checked against its Crossref record (DOI 10.1161/01.cir.86.1.232): authors, title, volume, issue and pages. [22] (Nanchen, *Heart* 2018) was checked against its Crossref record: author David Nanchen, volume 104, issue 13, pages 1048–1049, DOI 10.1136/heartjnl-2017-312731. Its full text is not accessible from this environment, so its content is not verified. A secondary summary reports thresholds of 70 and 80 bpm, which do not match the 60 to 100 bpm range found in consumer sources. No peer-reviewed source checked states a single adult resting range, and the sources disagree; the report therefore gives no normal range and describes 75 bpm as a model default. [23] (Fox et al. 2007) was checked against its Crossref record and reports rising risk above 60 bpm and a tachycardia threshold of 90 to 100 bpm. [24] (Ku 1997) was checked against its Crossref record and is cited for the context of arterial blood flow only; the 3–4 cP viscosity value is not confirmed by it. The Guyton and Hall textbook was looked for, but its resting-rate passage and ISBN were not confirmed, so it is not cited.

**Verification log (2026-10-13).** [6] was the only entry marked VERIFY.
Its authors, title, venue, volume, issue and pages were confirmed on its
PubMed Central record (PMC4677274) and the DOI added. Before writing
Chapter 2, the bibliographic details of [1], [3], [4] and [15] were also
checked against PubMed or publisher-indexed reference lists, and the
specific facts the chapter states from them (FFR cut-offs 0.75 and ≤ 0.80;
the FAME design; flow reserve as maximal over resting flow; training on
synthetically generated anatomies with a reduced-order model) were checked
against abstracts or secondary summaries. Chapter 2 cites nothing from these
papers beyond those facts.

**Where each is planned to be cited** (see `docs/report/outline.md`; [21]–[24] are cited in Chapter 5, Table 5.1):
[1]–[2] Ch. 2.1, 2.2; [3]–[4] Ch. 2.1, 5.4 (contrast with the pressure-drop
ratio); [5]–[6] Ch. 2.1, 5.6; [7]–[9] Ch. 2.2, 5.1; [10]–[14] Ch. 2.2,
2.4, 9; [15]–[18] Ch. 2.3, 5.3, 8.1; [19]–[20] Ch. 3.2, 6.1.
