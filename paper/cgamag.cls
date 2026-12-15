% cgamag.cls - our own template for the paper: a two-column magazine article on US letter, with a blue title band, sans-serif
% text of 9/12.2 pt, orange section bars, and blue "FIGURE n." captions closed by an orange rule. Written from scratch; the look
% follows Claudia Melis Tonti's article in IEEE Computer Graphics and Applications.
%
% In main.tex: \sptitle, \title, \author, \affil, \markboth (running heads), \jmonth, \pubyear, \jname, \jtitle (footers),
% \draftnote (first page), abstract, \maketitle, \chapterinitial (first words, with the drop cap), the sidebar environment, and
% IEEEbiography.
\NeedsTeXFormat{LaTeX2e}
\ProvidesClass{cgamag}[2026/12/14 CG&A look-alike for drafts]
\LoadClass[twocolumn,twoside,10pt]{article}

\RequirePackage[T1]{fontenc}
\RequirePackage[utf8]{inputenc}
\RequirePackage{textcomp}
\RequirePackage[scaled=0.92]{helvet}
\renewcommand{\familydefault}{\sfdefault}
\RequirePackage[helvet]{sfmath}
\RequirePackage{amsmath}
\RequirePackage{xcolor}
\RequirePackage{graphicx}
\RequirePackage{microtype}
\RequirePackage[letterpaper,left=1.10in,right=1.12in,top=1.36in,bottom=0.86in,columnsep=18pt,
                headheight=14pt,headsep=0.36in,footskip=0.36in]{geometry}
\RequirePackage{tikz}
\usetikzlibrary{backgrounds}
\RequirePackage{caption}
\RequirePackage{enumitem}
\RequirePackage{booktabs}
\RequirePackage{array}

\definecolor{csblue}{RGB}{0,107,163}
\definecolor{csorange}{RGB}{250,163,25}
\definecolor{csgrey}{RGB}{140,140,140}

% ------------------------------------------------------------------ sizes: 9 pt text on 12.2 pt lines
\renewcommand\normalsize{\@setfontsize\normalsize{9.4}{12.2}%
  \abovedisplayskip 7pt plus 2pt minus 2pt \belowdisplayskip \abovedisplayskip
  \abovedisplayshortskip 3pt plus 2pt \belowdisplayshortskip 5pt plus 2pt minus 2pt}
\renewcommand\small{\@setfontsize\small{8.3}{10.8}}
\renewcommand\footnotesize{\@setfontsize\footnotesize{7.6}{9.6}}
\renewcommand\scriptsize{\@setfontsize\scriptsize{6.6}{8}}
\normalsize
\setlength{\parindent}{11pt}
\setlength{\parskip}{0pt}
\frenchspacing
\emergencystretch 1.5em
\clubpenalty 8000 \widowpenalty 8000
\setlength{\textfloatsep}{13pt plus 4pt minus 3pt}
\setlength{\floatsep}{12pt plus 4pt minus 3pt}
\setlength{\dbltextfloatsep}{14pt plus 4pt minus 3pt}
\setlength{\dblfloatsep}{12pt plus 4pt minus 3pt}
\renewcommand{\topfraction}{0.92}\renewcommand{\bottomfraction}{0.6}\renewcommand{\textfraction}{0.06}
\renewcommand{\floatpagefraction}{0.8}\renewcommand{\dbltopfraction}{0.92}\renewcommand{\dblfloatpagefraction}{0.8}
\setcounter{topnumber}{3}\setcounter{dbltopnumber}{3}

% ------------------------------------------------------------------ data of the issue and of the article
\newcommand{\jvol}[1]{}\newcommand{\jnum}[1]{}\newcommand{\paper}[1]{}
\newcommand{\jmonth}[1]{\def\cs@month{#1}}\newcommand{\pubyear}[1]{\def\cs@year{#1}}
\newcommand{\jname}[1]{\def\cs@jname{#1}}\newcommand{\jtitle}[1]{\def\cs@jtitle{#1}}
\jmonth{}\pubyear{}\jname{}\jtitle{}
\newcommand{\sptitle}[1]{\def\cs@sptitle{#1}}\sptitle{}
\newcommand{\draftnote}[1]{\def\cs@note{#1}}\draftnote{}
\def\cs@authors{}\def\cs@sep{}
\renewcommand{\author}[1]{\g@addto@macro\cs@authors{\cs@sep{#1}\def\cs@sep{, }}}
\newcommand{\affil}[1]{\g@addto@macro\cs@authors{\cs@sep\textit{#1}\def\cs@sep{\\}}}
\long\def\abstract#1\end#2{\long\gdef\cs@abstract{#1}\end{abstract}}
\def\endabstract{}

% ------------------------------------------------------------------ first page
\newbox\cs@titlebox\newdimen\cs@extra
\renewcommand{\maketitle}{%
  \thispagestyle{csfirst}%
  % a title longer than two lines makes the blue band taller by what it needs
  \setbox\cs@titlebox\vbox{\hsize=6.28in\fontsize{21.5}{25.5}\bfseries\selectfont\raggedright\@title\par}%
  \cs@extra=\dimexpr\ht\cs@titlebox+\dp\cs@titlebox-26pt\relax\ifdim\cs@extra<0pt\cs@extra=0pt\fi
  \twocolumn[{%
    \vspace*{-0.78in}%
    \begin{tikzpicture}[remember picture,overlay]
      \node[anchor=north west,inner sep=0,text=white,align=left,text width=6.28in,
            font=\fontsize{21.5}{25.5}\bfseries\selectfont] (cstitle)
        at ([xshift=1.10in,yshift=-1.06in]current page.north west) {\raggedright\@title\par};
      \node[anchor=north west,inner sep=0,text=white,align=left,text width=6.28in,font=\fontsize{9.4}{12}\selectfont] (csauthors)
        at ([yshift=-0.22in]cstitle.south west) {\cs@authors};
      \begin{scope}[on background layer]
        \fill[csblue] (current page.north west) rectangle ([yshift=-0.16in]csauthors.south -| current page.east);
      \end{scope}
      \node[anchor=base west,inner sep=0,text=csorange,font=\fontsize{14}{16}\selectfont]
        at ([xshift=1.10in,yshift=-0.64in]current page.north west) {\MakeUppercase{\cs@sptitle}};
    \end{tikzpicture}%
    \vspace*{\dimexpr1.96in+\cs@extra}\par
    \hspace*{0.24in}\begin{minipage}{5.15in}\raggedright\fontsize{10.2}{13.9}\itshape\selectfont
      Abstract---\ignorespaces\cs@abstract\end{minipage}\par
    \vspace{0.42in}}]%
  \begingroup\renewcommand{\thefootnote}{}\renewcommand{\@makefntext}[1]{\noindent ##1}%
  \ifx\cs@note\@empty\else\footnotetext{\cs@note}\fi\endgroup}
\newcommand{\chapterinitial}[1]{\cs@initial#1\cs@end}
\def\cs@initial#1#2\cs@end{\noindent
  \setbox0=\hbox{\textcolor{csblue}{\fontsize{46}{46}\selectfont\textbf{#1}}}%
  \dimen0=\wd0 \advance\dimen0 by 4pt
  \hangindent=\dimen0 \hangafter=-3
  \hskip-\dimen0\smash{\raise-24.4pt\hbox to \dimen0{\box0\hfil}}\ignorespaces#2}

% ------------------------------------------------------------------ running heads
\def\cs@left{}\def\cs@right{}
\renewcommand{\markboth}[2]{\gdef\cs@left{#1}\gdef\cs@right{#2}}
\newcommand{\cs@head}[1]{{\fontsize{10.4}{12}\bfseries\selectfont\color{csgrey}\MakeUppercase{#1}}}
\newcommand{\cs@foot}[1]{{\fontsize{7.6}{9}\selectfont #1}}
\newcommand{\cs@page}{{\fontsize{9.6}{11}\bfseries\selectfont\thepage}}
\def\ps@csrunning{%
  \def\@evenhead{\begin{tikzpicture}[remember picture,overlay]
      \fill[csorange] ([yshift=-0.57in]current page.north west) rectangle ([xshift=0.69in,yshift=-0.815in]current page.north west);
      \node[anchor=base west,inner sep=0] at ([xshift=0.745in,yshift=-0.73in]current page.north west) {\cs@head{\cs@left}};
    \end{tikzpicture}\hfil}%
  \def\@oddhead{\hfil\begin{tikzpicture}[remember picture,overlay]
      \fill[csorange] ([yshift=-0.57in]current page.north east) rectangle ([xshift=-0.70in,yshift=-0.815in]current page.north east);
      \node[anchor=base east,inner sep=0] at ([xshift=-0.755in,yshift=-0.73in]current page.north east) {\cs@head{\cs@right}};
    \end{tikzpicture}}%
  \def\@evenfoot{\hspace*{-0.32in}\cs@page\hspace{0.9in}\cs@foot{\cs@jtitle}\hfil\cs@foot{\cs@month\ \cs@year}}%
  \def\@oddfoot{\cs@foot{\cs@month\ \cs@year}\hfil\cs@foot{\cs@jtitle}\hspace{0.9in}\cs@page\hspace*{-0.32in}}}
\def\ps@csfirst{\let\@evenhead\@empty\let\@oddhead\@empty
  \def\@oddfoot{\cs@foot{\cs@month\ \cs@year}\hfil\cs@foot{\cs@jname}\hfil\cs@foot{\cs@jtitle}\hspace{0.9in}\cs@page\hspace*{-0.32in}}%
  \let\@evenfoot\@oddfoot}
\pagestyle{csrunning}

% ------------------------------------------------------------------ headings
\setcounter{secnumdepth}{0}
\newcommand{\cs@bar}[1]{\noindent\fboxsep=2pt\colorbox{csorange}{\parbox[c][10.4pt][c]{\dimexpr\columnwidth-2\fboxsep}{%
  \raggedright\fontsize{11.6}{12}\bfseries\selectfont\color{white}\MakeUppercase{#1}}}\par}
\renewcommand\section{\@startsection{section}{1}{\z@}{-18pt plus -5pt minus -3pt}{4pt}{\cs@bar}}
\renewcommand\subsection{\@startsection{subsection}{2}{\z@}{-12pt plus -4pt minus -2pt}{2pt}%
  {\raggedright\fontsize{11.4}{13.4}\selectfont}}
\renewcommand\subsubsection{\@startsection{subsubsection}{3}{\z@}{7pt plus 2pt minus 1pt}{-0.5em}{\bfseries}}

% ------------------------------------------------------------------ captions, lists, tables
\DeclareCaptionFont{csblue}{\color{csblue}}
\DeclareCaptionFormat{csfig}{\fontsize{8.1}{12.2}\selectfont #1#2#3\par\vspace{3pt}{\color{csorange}\hrule height 1.5pt}}
\DeclareCaptionFormat{cstab}{\fontsize{8.1}{12.2}\selectfont #1#2#3\par}
\DeclareCaptionLabelFormat{csupper}{\MakeUppercase{#1}~#2}
\captionsetup{labelformat=csupper,labelfont={bf,csblue},labelsep=period,justification=justified,singlelinecheck=false}
\captionsetup[figure]{format=csfig,aboveskip=6pt,belowskip=0pt}
\captionsetup[table]{format=cstab,aboveskip=0pt,belowskip=4pt,position=top}
\setlist[itemize]{label=\raisebox{0.1ex}{\footnotesize$\bullet$},leftmargin=1.5em,labelsep=0.6em,itemsep=2pt,topsep=4pt,parsep=0pt}
\setlist[enumerate]{leftmargin=1.7em,itemsep=2pt,topsep=4pt,parsep=0pt}
\newcommand{\ra}[1]{\renewcommand{\arraystretch}{#1}}

% ------------------------------------------------------------------ sidebar: a box across a column or the page
\newsavebox{\cs@side}
\newenvironment{sidebar}[1]{\begin{lrbox}{\cs@side}\begin{minipage}{\dimexpr\linewidth-16pt}%
    \setlength{\parindent}{9pt}\fontsize{8.6}{11.3}\selectfont
    {\noindent\fontsize{11}{13}\bfseries\selectfont\color{csblue}\MakeUppercase{#1}\par\vspace{4pt}}\noindent\ignorespaces}%
  {\end{minipage}\end{lrbox}\setlength{\fboxsep}{8pt}\noindent\colorbox{csblue!8}{\usebox{\cs@side}}}

% ------------------------------------------------------------------ references and biographies
\renewcommand{\refname}{References}
\renewenvironment{thebibliography}[1]{\section{\refname}\fontsize{8}{10.6}\selectfont
  \list{\@arabic\c@enumiv.}{\settowidth\labelwidth{99.}\leftmargin\labelwidth\advance\leftmargin 5pt\labelsep 5pt
    \usecounter{enumiv}\let\p@enumiv\@empty\renewcommand\theenumiv{\@arabic\c@enumiv}\itemsep 1.2pt\parsep 0pt}%
  \sloppy\clubpenalty4000\widowpenalty4000\sfcode`\.\@m}{\endlist}
\newenvironment{IEEEbiography}[2][]{\par\addvspace{9pt}\noindent\textbf{#2}\ \ignorespaces}{\par}
\endinput
