# Assertion audit — Deep Residual Learning for Image Recognition

2015 · DOI `-` · arXiv `1512.03385` · sha256 `a442ddf70a5b35dc`

39 assertions, 0 conflict group(s), 0 unsupported sentence(s).

| # | assertion | relation | page | evidence | conf | checks |
| - | - | - | - | - | - | - |
| 1 | Deeper neural networks are more difficult to train. | `hasProperty` | p.1 | `Deeper neural networks are more difficult to train.` | 0.9 | NP-EVIDENCE-OK |
| 2 | An ensemble of these residual nets achieves 3.57% error on the ImageNet test set. | `achieves` | p.1 | `An ensemble of these residual nets achieves 3.57% error on the` | 0.9 | NP-EVIDENCE-OK |
| 3 | The depth of representations is of central importance for many visual recognition tasks. | `hasProperty` | p.1 | `The depth of representations is of central importance for` | 0.9 | NP-EVIDENCE-OK |
| 4 | Deep residual nets are foundations of our submissions to ILSVRC & COCO 2015 competitions1, where we  | `hasProperty` | p.1 | `Deep residual nets are foundations of our submissions to ILSVRC & COCO` | 0.9 | NP-NUM-UNIT, NP-EVIDENCE-OK |
| 5 | Deep convolutional neural networks [22, 21] have led to a series of breakthroughs for image classifi | `hasProperty` | p.1 | `Deep convolutional neural networks [22, 21] have led to a series of` | 0.9 | NP-EVIDENCE-OK |
| 6 | Deep networks naturally integrate low/mid/highlevel features [50] and classifiers in an end-to-end m | `relatedTo` | p.1 | `Deep networks naturally integrate low/mid/highlevel features [50] and ` | 0.75 | NP-NO-VERB |
| 7 | The deeper network has higher training error | `hasProperty` | p.1 | `deeper network has higher training error` | 0.9 | NP-EVIDENCE-OK |
| 8 | Similar phenomena on ImageNet is presented in Fig. 4. greatly benefited from very deep models. | `hasProperty` | p.1 | `Similar phenomena on ImageNet is presented in Fig. 4.` | 0.9 | NP-EVIDENCE-OK |
| 9 | Driven by the significance of depth, a question arises: Is learning better networks as easy as stack | `hasProperty` | p.1 | `a question arises: Is learning better` | 0.9 | NP-EVIDENCE-OK |
| 10 | An obstacle to answering this question was the notorious problem of vanishing/exploding gradients [1 | `hasProperty` | p.1 | `An obstacle to answering this question was the notorious problem of va` | 0.9 | NP-EVIDENCE-OK |
| 11 | When deeper networks are able to start converging, a degradation problem has been exposed: with the  | `hasProperty` | p.1 | `converging, a degradation problem has been exposed: with the network d` | 0.9 | NP-HEDGED, NP-EVIDENCE-OK |
| 12 | Unexpectedly, such degradation is not caused by overfitting, and adding more layers to a suitably de | `hasProperty` | p.1 | `Unexpectedly, such degradation is not caused by overfitting, and addin` | 0.9 | NP-NEGATED, NP-EVIDENCE-OK |
| 13 | The degradation (of training accuracy) indicates | `reports` | p.1 | `degradation (of training accuracy)` | 0.61 | NP-EVIDENCE-INSUFFICIENT, NP-HEDGED |
| 14 | There exists a solution by construction to the deeper model: the added layers are identity mapping | `hasProperty` | p.1 | `There exists a solution by construction to the deeper model: the added` | 0.61 | NP-EVIDENCE-INSUFFICIENT |
| 15 | The existence of this constructed solution indicates that a deeper model should produce no higher tr | `reports` | p.1 | `The existence of this constructed solution indicates that a deeper mod` | 0.9 | NP-HEDGED, NP-NEGATED, NP-EVIDENCE-OK |
| 16 | Residual learning: a building block. are comparably good or better than the constructed solution (or | `hasProperty` | p.1 | `Residual learning: a building block. are comparably good or better` | 0.9 | NP-EVIDENCE-OK |
| 17 | The original mapping is recast into F(x)+x. | `hasProperty` | p.1 | `original mapping is recast` | 0.9 | NP-EVIDENCE-OK |
| 18 | To the extreme, if an identity mapping were optimal, it would be easier to push the residual to zero | `hasProperty` | p.1 | `extreme, if an identity mapping were optimal, it would` | 0.9 | NP-EVIDENCE-OK |
| 19 | The formulation of F(x)+x can be realized by feedforward neural networks with “shortcut connections” | `relatedTo` | p.1 | `The formulation of F(x)+x can be realized by feedforward neural networ` | 0.75 | NP-NO-VERB |
| 20 | Shortcut connections [2, 34, 49] are those skipping one or more layers. | `hasProperty` | p.1 | `Shortcut connections [2, 34, 49] are those skipping one or more` | 0.9 | NP-EVIDENCE-OK |
| 21 | In our case, the shortcut connections simply perform identity mapping, and their outputs are added t | `hasProperty` | p.1 | `the shortcut connections simply perform identity mapping, and their ou` | 0.9 | NP-EVIDENCE-OK |
| 22 | The entire network can still be trained end-to-end by SGD with backpropagation | `trains` | p.1 | `The entire network can still be trained end-to-end by SGD` | 0.9 | NP-EVIDENCE-OK |
| 23 | Similar phenomena are also shown on the CIFAR-10 set [20], suggesting | `hasProperty` | p.1 | `Similar phenomena are also shown on the CIFAR-10 set [20]` | 0.9 | NP-HEDGED, NP-EVIDENCE-OK |
| 24 | Our 152layer residual net is the deepest network ever presented on ImageNet, while still having lowe | `hasProperty` | p.1 | `Our 152layer residual net is the deepest network ever presented on Ima` | 0.9 | NP-EVIDENCE-OK |
| 25 | Our ensemble has 3.57% top-5 error on the ImageNet test set, and won the 1st place in the ILSVRC 201 | `hasProperty` | p.1 | `ensemble has 3.57% top-5` | 0.9 | NP-EVIDENCE-OK |
| 26 | The extremely deep representations also have excellent generalization performance on other recogniti | `hasProperty` | p.1 | `The extremely deep representations also have excellent generalization ` | 0.9 | NP-EVIDENCE-OK |
| 27 | In image recognition, VLAD [18] is a representation that encodes by the residual vectors with respec | `hasProperty` | p.1 | `recognition, VLAD [18] is a representation that encodes by` | 0.9 | NP-EVIDENCE-OK |
| 28 | Fisher Vector [30] can be formulated as a probabilistic version [18] of VLAD. | `relatedTo` | p.1 | `Fisher Vector [30] can be formulated as a probabilistic version [18] o` | 0.75 | NP-NO-VERB |
| 29 | Both of them are powerful shallow representations for image retrieval and classification [4, 48]. | `hasProperty` | p.1 | `Both of them are powerful shallow representations for image retrieval ` | 0.9 | NP-EVIDENCE-OK |
| 30 | For vector quantization, encoding residual vectors [17] is shown to be more effective than encoding  | `hasProperty` | p.1 | `quantization, encoding residual vectors [17] is shown to be more effec` | 0.9 | NP-EVIDENCE-OK |
| 31 | In low-level vision and computer graphics, for solving Partial Differential Equations (PDEs), the wi | `uses` | p.1 | `for solving Partial Differential Equations (PDEs), the widely used Mul` | 0.9 | NP-EVIDENCE-OK |
| 32 | An alternative to Multigrid is hierarchical basis preconditioning [45, 46], which relies on variable | `hasProperty` | p.1 | `An alternative to Multigrid is hierarchical basis preconditioning [45,` | 0.9 | NP-EVIDENCE-OK |
| 33 | An early practice of training multi-layer perceptrons (MLPs) is to add a linear layer connected from | `trains` | p.1 | `An early practice of training multi-layer perceptrons (MLPs) is to add` | 0.9 | NP-EVIDENCE-OK |
| 34 | In [44, 24], a few intermediate layers are directly connected to auxiliary classifiers for addressin | `hasProperty` | p.1 | `In [44, 24], a few intermediate layers are directly connected to auxil` | 0.9 | NP-EVIDENCE-OK |
| 35 | The papers of [39, 38, 31, 47] propose methods for centering layer responses, gradients, and propaga | `proposes` | p.1 | `The papers of [39, 38, 31, 47] propose methods for centering layer` | 0.9 | NP-EVIDENCE-OK |
| 36 | In [44], an “inception” layer is composed of a shortcut branch and a few deeper branches. | `hasProperty` | p.1 | `In [44], an “inception” layer is composed of a shortcut branch` | 0.9 | NP-EVIDENCE-OK |
| 37 | Concurrent with our work, “highway networks” [42, 43] present shortcut connections with gating funct | `proposes` | p.1 | `Concurrent with our work, “highway networks” [42, 43] present shortcut` | 0.9 | NP-EVIDENCE-OK |
| 38 | These gates are data-dependent and have parameters, in contrast to our identity shortcuts that are p | `hasProperty` | p.1 | `gates are data-dependent and have parameters, in contrast` | 0.9 | NP-EVIDENCE-OK |
| 39 | On the contrary, our formulation always learns residual functions; our identity shortcuts are never  | `hasProperty` | p.1 | `is “closed” (approaching zero), the layers in highway networks represe` | 0.9 | NP-NEGATED, NP-EVIDENCE-OK |
